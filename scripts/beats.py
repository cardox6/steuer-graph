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


def written_keys(events: list[dict]) -> set[str]:
    """Node keys a call wrote (its node_written events)."""
    return {(e.get("node") or {}).get("key") for e in events if e.get("type") == "node_written"} - {None}


def check_beats(events: list[dict], part: str, call1_written: set[str] | None = None) -> list[tuple[str, bool]]:
    """`call1_written`: for call 2, the keys call 1 wrote; then only call 1's own Interaction counts as memory."""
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
                (k in call1_written) if call1_written is not None
                else (k.startswith("Interaction:") and not k.startswith("Interaction:I0"))
                for e in _queries(events) for k in e.get("nodes") or [])),
            ("call logged", logged),
        ]
    raise ValueError(f"unknown part: {part}")


def main(argv: list[str] | None = None, root: Path | None = None) -> int:
    from app.feed import valid_call_id

    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("call")
    p.add_argument("--part", choices=["call1", "call2"], required=True)
    p.add_argument("--after", help="call 2 only: the call id of call 1, whose summary call 2 must read back")
    args = p.parse_args(argv)
    root = root or Path(os.environ.get("RECORDINGS_DIR", "recordings"))

    def load(call: str) -> list[dict] | None:
        f = root / call / "events.jsonl"
        if not valid_call_id(call) or not f.exists():
            print(f"No events for call {call}")
            return None
        return [json.loads(line) for line in f.read_text(encoding="utf-8").splitlines() if line.strip()]

    if args.part == "call2" and not args.after:
        print("call2 needs --after <call1 id>: only call 1's own summary counts as remembering it")
        return 1
    events = load(args.call)
    call1 = load(args.after) if args.after else None
    if events is None or (args.after and call1 is None):
        return 1
    beats = check_beats(events, args.part, written_keys(call1) if call1 is not None else None)
    for name, ok in beats:
        print(f"{'✓' if ok else '✗'} {name}")
    return 0 if all(ok for _, ok in beats) else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    sys.exit(main())
