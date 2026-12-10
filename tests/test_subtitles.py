"""Subtitles: lines from the event feed, Jonas matched to his script, English from Azure Translator."""

import json
from pathlib import Path

import httpx

from scripts.subtitles import TranslatorError, build_lines, main, match_script, translate

SCRIPT = Path(__file__).resolve().parent.parent / "story" / "jonas_lines.json"


def ev(type, t, **p):
    return {"type": type, "t": t, **p}


def call1():
    return json.loads(SCRIPT.read_text(encoding="utf-8"))["call1"]


def test_lena_line_starts_when_she_starts_speaking():
    assert build_lines([ev("agent_state", 1.0, state="speaking"), ev("agent_state", 4.0, state="listening"),
                        ev("agent_said", 4.1, text="Guten Tag.")]) == [{"who": "lena", "start": 1.0, "end": 4.0, "de": "Guten Tag."}]


def test_each_turn_binds_to_its_own_speaking_state():
    lines = build_lines([
        ev("user_state", 0.5, state="speaking"), ev("user_state", 2.0, state="listening"),
        ev("user_said", 2.2, text="Hallo."),
        ev("agent_state", 2.5, state="speaking"), ev("agent_state", 5.0, state="listening"),
        ev("agent_said", 5.1, text="Guten Tag."),
        ev("user_state", 6.0, state="speaking"), ev("user_said", 7.5, text="Danke."),
    ])
    assert [(l["who"], l["start"], l["end"]) for l in lines] == [("jonas", 0.5, 2.0), ("lena", 2.5, 5.0), ("jonas", 6.0, 7.5)]


def test_jonas_line_matches_the_script_despite_asr_spelling():
    assert match_script(["Ich wollte mal hören wie es um meine Steuer Erklärung für 2025 steht"], call1()) == [1]


def test_unscripted_utterance_gets_no_line():
    assert match_script(["Ähm ja"], call1()) == [None]


def test_matching_never_goes_backwards():
    script = [{"de": "Eins zwei drei"}, {"de": "Vier fünf sechs"}]
    assert match_script(["vier fünf sechs", "eins zwei drei"], script) == [1, None]


def test_translator_request_shape():
    seen = {}

    def post(url, params, headers, json, timeout):
        seen.update(params=params, headers=headers, json=json)
        return httpx.Response(200, json=[{"translations": [{"text": "Good day."}]}], request=httpx.Request("POST", url))

    assert translate(["Guten Tag."], "k", "swedencentral", post=post) == ["Good day."]
    assert seen["params"]["from"] == "de" and seen["params"]["to"] == "en"
    assert seen["headers"]["Ocp-Apim-Subscription-Region"] == "swedencentral" and seen["json"] == [{"Text": "Guten Tag."}]


def test_translator_error_never_carries_the_key():
    def post(url, params, headers, json, timeout):
        return httpx.Response(401, text="bad key secret-123", request=httpx.Request("POST", url))

    try:
        translate(["Hallo."], "secret-123", "swedencentral", post=post)
    except TranslatorError as e:
        assert str(e) == "Translator answered 401"
    else:
        raise AssertionError("expected TranslatorError")


def test_translator_failure_writes_no_file(tmp_path):
    d = tmp_path / "c1"
    d.mkdir()
    (d / "events.jsonl").write_text(
        json.dumps({"type": "agent_state", "t": 0.5, "state": "speaking"}) + "\n"
        + json.dumps({"type": "agent_said", "t": 1.0, "text": "Guten Tag."}) + "\n", encoding="utf-8")

    def failing(*a, **kw):
        raise TranslatorError("Translator answered 401")

    assert main(["c1", "--part", "call1"], root=tmp_path, translate=failing) == 1
    assert not (tmp_path / "c1" / "subtitles.json").exists()


def test_jonas_gets_script_english_and_lena_gets_translated(tmp_path, capsys):
    d = tmp_path / "c1"
    d.mkdir()
    events = [
        ev("user_state", 0.4, state="speaking"), ev("user_state", 2.0, state="listening"),
        ev("user_said", 2.1, text="Hallo hier ist Jonas Brückner"),
        ev("agent_state", 2.5, state="speaking"), ev("agent_state", 4.0, state="listening"),
        ev("agent_said", 4.1, text="Guten Tag, Herr Brückner."),
        ev("user_state", 5.0, state="speaking"), ev("user_said", 5.8, text="Ähm ja"),
    ]
    (d / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
    asked = []

    def fake(texts, key, region):
        asked.extend(texts)
        return ["Good day, Mr Brückner."]

    assert main(["c1", "--part", "call1"], root=tmp_path, translate=fake) == 0
    out = json.loads((d / "subtitles.json").read_text(encoding="utf-8"))
    assert out == [
        {"who": "jonas", "start": 0.4, "end": 2.0, "de": "Hallo, hier ist Jonas Brückner.", "en": "Hi, this is Jonas Brückner."},
        {"who": "lena", "start": 2.5, "end": 4.0, "de": "Guten Tag, Herr Brückner.", "en": "Good day, Mr Brückner."},
    ]
    assert asked == ["Guten Tag, Herr Brückner."]
    assert 'unscripted: "Ähm ja" at 5.8s' in capsys.readouterr().out


def test_a_line_split_into_two_transcripts_stays_one_line():
    """ASR may cut one spoken line into two final transcripts inside the same speaking turn."""
    lines = build_lines([
        ev("user_state", 0.2, state="speaking"), ev("user_state", 0.6, state="listening"),  # a cough, no transcript
        ev("user_state", 3.0, state="speaking"),
        ev("user_said", 5.0, text="Ich wollte mal hören,"),
        ev("user_said", 6.4, text="wie es um meine Steuererklärung für 2025 steht."),
        ev("user_state", 6.5, state="listening"),
    ])
    assert lines == [{"who": "jonas", "start": 3.0, "end": 6.5,
                      "de": "Ich wollte mal hören, wie es um meine Steuererklärung für 2025 steht."}]


def test_a_split_line_still_matches_its_script_line():
    lines = build_lines([
        ev("user_state", 3.0, state="speaking"),
        ev("user_said", 5.0, text="Ich wollte mal hören"), ev("user_said", 6.4, text="wie es um meine Steuererklärung steht"),
        ev("user_state", 6.5, state="listening"),
    ])
    assert match_script([l["de"] for l in lines], call1()) == [1]


def test_a_line_with_no_speaking_state_gets_an_estimated_time_before_its_transcript():
    [line] = build_lines([ev("agent_said", 10.0, text="Guten Tag, Herr Brückner, wie kann ich helfen?")])
    assert line["end"] == 10.0 and 1.0 <= 10.0 - line["start"] <= 6.0
    assert line["estimated"] is True


def test_estimated_lines_are_reported(tmp_path, capsys):
    d = tmp_path / "c1"
    d.mkdir()
    (d / "events.jsonl").write_text(json.dumps(ev("agent_said", 10.0, text="Guten Tag.")) + "\n", encoding="utf-8")
    assert main(["c1", "--part", "call1"], root=tmp_path, translate=lambda t, k, r: ["Good day."]) == 0
    assert 'untimed: "Guten Tag." at 10.0s' in capsys.readouterr().out
