"""Check that every story beat fired in a recorded call.

    uv run python scripts/beats.py <call_id> --part call1|call2

Prints ✓ or ✗ per beat and exits 1 if any is missing: retake the call before
building subtitles for it. Beats are read from the event feed only, so a ✓
means the graph really was queried or written, not that Lena said so.
"""

import argparse
import json
import os
import sys
from pathlib import Path

JONAS = "Mandant:M002"


def _queries(events: list[dict], endpoint: str | None = None) -> list[dict]:
    return [e for e in events if e.get("type") == "query" and (endpoint is None or e.get("endpoint") == endpoint)]


def _names(e: dict, key: str) -> bool:
    return key in (e.get("nodes") or [])


def _state(events: list[dict], key: str, status: str) -> bool:
    return any((e.get("states") or {}).get(key) == status for e in _queries(events))


def check_beats(events: list[dict], part: str) -> list[tuple[str, bool]]:
    status = [e for e in _queries(events, "status") if _names(e, JONAS)]
    why = lambda p: any((e.get("params") or {}).get("paragraph") == p for e in _queries(events, "why"))
    logged = any(e.get("type") == "node_written" for e in events)
    if part == "call1":
        said = " ".join(e.get("text") or "" for e in events if e.get("type") == "agent_said")
        return [
            ("status read", bool(status)),
            ("earlier call in the answer", any(_names(e, "Interaction:I003") for e in status)),
            ("§ 35a explained", why("35a")),
            ("commute", why("9") or any(_names(e, "Beleg:B005") for e in _queries(events, "missing"))),
            ("deadline said", "März" in said or "Januar" in said),
            ("call logged", logged),
        ]
    if part == "call2":
        return [
            ("status read", bool(status)),
            ("invoice arrived", _state(events, "Beleg:B004", "vorhanden")),
            ("commute still missing", _state(events, "Beleg:B005", "fehlt")),
            ("call-1 memory read", any(
                k.startswith("Interaction:") and not k.startswith("Interaction:I0")
                for e in _queries(events) for k in e.get("nodes") or [])),
            ("call logged", logged),
        ]
    raise ValueError(f"unknown part: {part}")


def main(argv: list[str] | None = None, root: Path | None = None) -> int:
    from app.feed import valid_call_id

    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("call")
    p.add_argument("--part", choices=["call1", "call2"], required=True)
    args = p.parse_args(argv)
    f = (root or Path(os.environ.get("RECORDINGS_DIR", "recordings"))) / args.call / "events.jsonl"
    if not valid_call_id(args.call) or not f.exists():
        print(f"No events for call {args.call}")
        return 1
    events = [json.loads(line) for line in f.read_text(encoding="utf-8").splitlines() if line.strip()]
    beats = check_beats(events, args.part)
    for name, ok in beats:
        print(f"{'✓' if ok else '✗'} {name}")
    return 0 if all(ok for _, ok in beats) else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    sys.exit(main())
