"""Build German and English subtitles for a recorded call.

    uv run python scripts/subtitles.py <call_id> --part call1|call2

Timing comes from the event feed (recordings/<call>/events.jsonl): a line starts
when its speaker starts speaking. Jonas's lines are matched to his script
(story/jonas_lines.json), so the subtitle shows what he meant to say, spelled
right, with the script's English. Lena's words are her own, so they are
translated by Azure AI Translator. The file is written only when every step
succeeded.
"""

import argparse
import difflib
import json
import os
import re
import sys
from pathlib import Path

import httpx

STORY = Path(__file__).resolve().parent.parent / "story" / "jonas_lines.json"
TRANSLATOR_URL = "https://api.cognitive.microsofttranslator.com/translate"
MIN_RATIO = 0.6
WHO = {"user": "jonas", "agent": "lena"}


class TranslatorError(Exception):
    """Azure Translator refused or failed. The message never contains the key."""


CHARS_PER_S = 14  # German at a calm phone pace


def _estimated_span(text: str) -> float:
    """How long a line takes to say, for a line whose speaking state is missing."""
    return min(6.0, max(1.0, len(text) / CHARS_PER_S))


def build_lines(events: list[dict]) -> list[dict]:
    """One line per speaking turn, timed by its speaker's `speaking` state.

    A transcript binds to the latest `speaking` state of its speaker. If a line
    already holds that state, speech recognition cut one turn into two
    transcripts, and the text joins that line. A transcript with no speaking
    state before it gets an estimated span ending at the transcript, marked
    `estimated`, so the replay still shows it.
    """
    lines: list[dict] = []
    line_of: dict[int, int] = {}  # speaking-state index -> its line
    for i, ev in enumerate(events):
        side = ev.get("type", "").removesuffix("_said")
        if side not in WHO or not ev.get("text") or ev["type"] == side:
            continue
        state_type = f"{side}_state"
        latest = next(
            (j for j in range(i - 1, -1, -1)
             if events[j].get("type") == state_type and events[j].get("state") == "speaking"
             and events[j]["t"] <= ev["t"]),
            None,
        )
        if latest is not None and latest in line_of:
            line = lines[line_of[latest]]
            line["de"] = f"{line['de']} {ev['text']}"
            line["end"] = max(line["end"], ev["t"])
            continue
        if latest is None:
            line = {"who": WHO[side], "start": round(max(0.0, ev["t"] - _estimated_span(ev["text"])), 3),
                    "end": ev["t"], "de": ev["text"], "estimated": True}
        else:
            end = next(
                (e["t"] for e in events[latest + 1:]
                 if e.get("type") == state_type and e.get("state") != "speaking"),
                ev["t"],
            )
            line = {"who": WHO[side], "start": events[latest]["t"], "end": end, "de": ev["text"]}
            line_of[latest] = len(lines)
        lines.append(line)
    return lines


def _fold(text: str) -> str:
    """Lowercase, umlauts folded like app.queries._fold, punctuation and extra spaces gone."""
    t = text.lower()
    for a, b in (("ä", "a"), ("ö", "o"), ("ü", "u"), ("ß", "ss"), ("ae", "a"), ("oe", "o"), ("ue", "u")):
        t = t.replace(a, b)
    return " ".join(re.sub(r"[^\w\s]", " ", t).split())


def match_script(asr_lines: list[str], script: list[dict]) -> list[int | None]:
    """Index of the script line each ASR line says, or None. Never goes backwards."""
    out: list[int | None] = []
    pos = 0
    for heard in asr_lines:
        h = _fold(heard)
        best, best_ratio = None, 0.0
        for k in range(pos, len(script)):
            r = difflib.SequenceMatcher(None, h, _fold(script[k]["de"])).ratio()
            if r > best_ratio:
                best, best_ratio = k, r
        if best is not None and best_ratio >= MIN_RATIO:
            out.append(best)
            pos = best + 1
        else:
            out.append(None)
    return out


def translate(texts: list[str], key: str | None, region: str | None, post=httpx.post) -> list[str]:
    """German to English, all texts in one request."""
    if not texts:
        return []
    if not key or not region:
        raise TranslatorError("AZURE_TRANSLATOR_KEY and AZURE_TRANSLATOR_REGION must be set in .env")
    r = post(
        TRANSLATOR_URL,
        params={"api-version": "3.0", "from": "de", "to": "en"},
        headers={
            "Ocp-Apim-Subscription-Key": key,
            "Ocp-Apim-Subscription-Region": region,
            "Content-Type": "application/json",
        },
        json=[{"Text": t} for t in texts],
        timeout=20.0,
    )
    if r.status_code != 200:
        raise TranslatorError(f"Translator answered {r.status_code}")
    return [item["translations"][0]["text"] for item in r.json()]


def main(argv: list[str] | None = None, root: Path | None = None, translate=translate) -> int:
    from app.feed import valid_call_id

    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("call")
    p.add_argument("--part", choices=["call1", "call2"], required=True)
    args = p.parse_args(argv)
    root = root or Path(os.environ.get("RECORDINGS_DIR", "recordings"))

    if not valid_call_id(args.call):
        print(f"Not a call id: {args.call}")
        return 1
    events_file = root / args.call / "events.jsonl"
    if not events_file.exists():
        print(f"No events for call {args.call} in {root}")
        return 1
    events = [json.loads(line) for line in events_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    script = json.loads(STORY.read_text(encoding="utf-8"))[args.part]

    lines = build_lines(events)
    for line in lines:
        if line.get("estimated"):
            print(f'untimed: "{line["de"]}" at {line["end"]}s (no speaking state; shown for an estimated span)')
    jonas = [l for l in lines if l["who"] == "jonas"]
    for line, k in zip(jonas, match_script([l["de"] for l in jonas], script)):
        if k is None:
            print(f'unscripted: "{line["de"]}" at {_said_t(events, line)}s')
            line["drop"] = True
        else:
            line["de"], line["en"] = script[k]["de"], script[k]["en"]

    lena = [l for l in lines if l["who"] == "lena"]
    try:
        english = translate([l["de"] for l in lena], os.environ.get("AZURE_TRANSLATOR_KEY"), os.environ.get("AZURE_TRANSLATOR_REGION"))
    except (TranslatorError, httpx.HTTPError) as e:
        print(f"Translation failed: {e}")
        return 1
    for line, en in zip(lena, english):
        line["en"] = en

    out = [l for l in lines if not l.get("drop")]
    (root / args.call / "subtitles.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(out)} lines -> {root / args.call / 'subtitles.json'}")
    return 0


def _said_t(events: list[dict], line: dict) -> float:
    """When the transcript of an unscripted line arrived (what the rehearsal log shows)."""
    return next((e["t"] for e in events if e.get("type") == "user_said" and e.get("text") == line["de"]), line["end"])


if __name__ == "__main__":
    from dotenv import find_dotenv, load_dotenv

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    load_dotenv(find_dotenv(usecwd=True))
    sys.exit(main())
