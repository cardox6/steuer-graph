"""The beat check: every story beat of a recorded call fired."""

import json

from scripts.beats import check_beats, main

CALL1 = [
    {"type": "query", "endpoint": "status", "params": {}, "nodes": ["Mandant:M002", "Interaction:I003"], "states": {}},
    {"type": "query", "endpoint": "why", "params": {"paragraph": "35a"}, "nodes": [], "states": {}},
    {"type": "query", "endpoint": "missing", "params": {}, "nodes": ["Beleg:B005"], "states": {}},
    {"type": "agent_said", "text": "Bitte bis zum fünfzehnten Januar."},
    {"type": "node_written", "node": {"key": "Interaction:u1"}},
]


def test_all_call1_beats_found():
    assert all(ok for _, ok in check_beats(CALL1, "call1"))


def test_missing_beat_is_reported():
    assert dict(check_beats([], "call2"))["invoice arrived"] is False


def test_commute_also_counts_when_paragraph_9_is_explained():
    evs = [{"type": "query", "endpoint": "why", "params": {"paragraph": "9"}, "nodes": [], "states": {}}]
    assert dict(check_beats(evs, "call1"))["commute"] is True


def test_earlier_call_must_be_in_the_status_answer():
    evs = [{"type": "query", "endpoint": "status", "params": {}, "nodes": ["Mandant:M002"], "states": {}},
           {"type": "query", "endpoint": "why", "params": {"paragraph": "35a"}, "nodes": ["Interaction:I003"], "states": {}}]
    beats = dict(check_beats(evs, "call1"))
    assert beats["status read"] is True and beats["earlier call in the answer"] is False


def test_all_call2_beats_found():
    evs = [{"type": "query", "endpoint": "status", "params": {},
            "nodes": ["Mandant:M002", "Interaction:I003", "Interaction:a1b2"],
            "states": {"Beleg:B004": "vorhanden", "Beleg:B005": "fehlt"}},
           {"type": "node_written", "node": {"key": "Interaction:c3d4"}}]
    assert all(ok for _, ok in check_beats(evs, "call2"))


def test_seeded_calls_do_not_count_as_call1_memory():
    evs = [{"type": "query", "endpoint": "status", "params": {}, "nodes": ["Mandant:M002", "Interaction:I003"], "states": {}}]
    assert dict(check_beats(evs, "call2"))["call-1 memory read"] is False


def test_cli_exits_1_when_a_beat_is_missing(tmp_path, capsys):
    d = tmp_path / "c1"
    d.mkdir()
    (d / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in CALL1[:-1]), encoding="utf-8")
    assert main(["c1", "--part", "call1"], root=tmp_path) == 1
    out = capsys.readouterr().out
    assert "✗ call logged" in out and "✓ status read" in out


def test_call2_memory_must_be_call1s_own_interaction():
    """A failed call-2 take also writes an Interaction; reading that back is not remembering call 1."""
    evs = [{"type": "query", "endpoint": "status", "params": {},
            "nodes": ["Mandant:M002", "Interaction:failedtake"], "states": {}}]
    assert dict(check_beats(evs, "call2", call1_written={"Interaction:call1"}))["call-1 memory read"] is False
    evs[0]["nodes"].append("Interaction:call1")
    assert dict(check_beats(evs, "call2", call1_written={"Interaction:call1"}))["call-1 memory read"] is True


def test_cli_call2_reads_call1s_written_node(tmp_path, capsys):
    (tmp_path / "c1").mkdir()
    (tmp_path / "c1" / "events.jsonl").write_text(
        json.dumps({"type": "node_written", "node": {"key": "Interaction:call1"}}) + "\n", encoding="utf-8")
    (tmp_path / "c2").mkdir()
    (tmp_path / "c2" / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in [
        {"type": "query", "endpoint": "status", "params": {}, "nodes": ["Mandant:M002", "Interaction:call1"],
         "states": {"Beleg:B004": "vorhanden", "Beleg:B005": "fehlt"}},
        {"type": "node_written", "node": {"key": "Interaction:call2"}}]), encoding="utf-8")
    assert main(["c2", "--part", "call2", "--after", "c1"], root=tmp_path) == 0
    assert main(["c2", "--part", "call2"], root=tmp_path) == 1
    assert "--after" in capsys.readouterr().out
