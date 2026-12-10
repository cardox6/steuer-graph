"""Dropping a failed take: only the Interaction that take wrote goes, never a seeded one.

The second test writes one Interaction to Aura through the API and drops it again.
"""

import os
import time

from dotenv import load_dotenv
from fastapi.testclient import TestClient
import pytest
from neo4j import GraphDatabase

from scripts.drop_take import main, written_interactions

load_dotenv()


def test_only_agent_written_interactions_are_picked():
    events = [
        {"type": "node_written", "node": {"key": "Interaction:4f1c-uuid"}},
        {"type": "node_written", "node": {"key": "Interaction:I001"}},  # seeded id: never touched
        {"type": "node_written", "node": {"key": "Beleg:B004"}},
        {"type": "query", "nodes": ["Interaction:other"]},
    ]
    assert written_interactions(events) == ["4f1c-uuid"]


@pytest.mark.aura
def test_drop_take_deletes_the_takes_interaction(tmp_path, monkeypatch):
    monkeypatch.setenv("RECORDINGS_DIR", str(tmp_path))
    from app.main import app

    with TestClient(app) as client:
        client.post("/events", json={"call": "take1", "type": "call_started", "ts": time.time(), "src": "agent"})
        iid = client.post("/interaction", json={"mandant": "M002", "zusammenfassung": "Verworfene Aufnahme."},
                          headers={"X-Call-Id": "take1"}).json()["interaction_id"]

    assert main(["take1"], root=tmp_path) == 0
    with GraphDatabase.driver(os.environ["NEO4J_URI"], auth=(os.environ["NEO4J_USERNAME"], os.environ["NEO4J_PASSWORD"])) as d:
        left = d.execute_query("MATCH (i:Interaction {id:$id}) RETURN count(i) AS n", id=iid,
                               database_=os.environ.get("NEO4J_DATABASE")).records[0]["n"]
    assert left == 0
