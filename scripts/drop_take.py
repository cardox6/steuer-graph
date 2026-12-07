"""Throw away a failed take: delete the Interaction that one recorded call wrote.

    uv run python scripts/drop_take.py <call_id>

Every take of a call writes a summary node before hanging up. A retake of call 2
would otherwise read the failed take's summary as "last time", not call 1's.
Only the nodes named in that call's own node_written events are deleted, and
never a seeded Interaction (ids like 'I001'). Unlike reset_demo.py, call 1 and
the post_arrives state stay as they are. The call's recordings folder is kept.
"""

import argparse
import json
import os
import sys
from pathlib import Path


def written_interactions(events: list[dict]) -> list[str]:
    """Ids of the Interactions this call wrote, seeded ids excluded."""
    out = []
    for e in events:
        key = (e.get("node") or {}).get("key", "") if e.get("type") == "node_written" else ""
        if key.startswith("Interaction:") and not key.startswith("Interaction:I0"):
            out.append(key.removeprefix("Interaction:"))
    return out


def main(argv: list[str] | None = None, root: Path | None = None) -> int:
    from dotenv import load_dotenv
    from neo4j import GraphDatabase

    from app.feed import valid_call_id

    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("call")
    args = p.parse_args(argv)
    f = (root or Path(os.environ.get("RECORDINGS_DIR", "recordings"))) / args.call / "events.jsonl"
    if not valid_call_id(args.call) or not f.exists():
        print(f"No events for call {args.call}")
        return 1
    ids = written_interactions([json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()])
    if not ids:
        print(f"Call {args.call} wrote no Interaction; nothing to drop.")
        return 0
    load_dotenv()
    with GraphDatabase.driver(os.environ["NEO4J_URI"], auth=(os.environ["NEO4J_USERNAME"], os.environ["NEO4J_PASSWORD"])) as d:
        n = d.execute_query(
            "MATCH (i:Interaction) WHERE i.id IN $ids AND NOT i.id STARTS WITH 'I0' DETACH DELETE i RETURN count(*) AS n",
            ids=ids, database_=os.environ.get("NEO4J_DATABASE"),
        ).records[0]["n"]
    print(f"Dropped {n} Interaction(s) written by {args.call}.")
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    sys.exit(main())
