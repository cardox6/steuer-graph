"""The API's event feed against live Aura: traced queries, WebSocket, snapshot.

Logs go to a temp RECORDINGS_DIR; the one Interaction written is deleted again.
"""

import os
import time

import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from neo4j import GraphDatabase

from app.main import app

load_dotenv()
pytestmark = pytest.mark.aura


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("RECORDINGS_DIR", str(tmp_path))
    with TestClient(app) as c:
        yield c


def _start(client, call="t1"):
    r = client.post("/events", json={"call": call, "type": "call_started", "ts": time.time(), "src": "agent", "provider": "test"})
    assert r.status_code == 202, r.text


def _has_private(o):
    if isinstance(o, dict):
        return any(k.startswith("_") or _has_private(v) for k, v in o.items())
    if isinstance(o, list):
        return any(_has_private(v) for v in o)
    return False


def test_traced_status_logs_nodes_and_hides_ids_from_lena(client):
    _start(client)
    body = client.get("/status/Jonas Bruckner", headers={"X-Call-Id": "t1"}).json()
    assert not _has_private(body)
    q = [e for e in client.get("/calls/t1/events").json() if e["type"] == "query"][0]
    assert q["endpoint"] == "status" and "Beleg:B004" in q["nodes"] and q["ms"] > 0 and q["server_ms"] >= 0


def test_traced_missing_and_why_hide_ids(client):
    _start(client)
    assert not _has_private(client.get("/missing/M002", headers={"X-Call-Id": "t1"}).json())
    assert not _has_private(client.get("/why/35a", headers={"X-Call-Id": "t1"}).json())
    ends = [e["endpoint"] for e in client.get("/calls/t1/events").json() if e["type"] == "query"]
    assert ends == ["missing", "why"]


def test_query_without_call_header_logs_nothing(client):
    _start(client)
    client.get("/status/M002")
    assert [e["type"] for e in client.get("/calls/t1/events").json()] == ["call_started"]


def test_bad_call_id_is_422(client):
    r = client.post("/events", json={"call": "../x", "type": "call_started", "ts": 1, "src": "agent"})
    assert r.status_code == 422


def test_event_for_unknown_call_is_404(client):
    assert client.post("/events", json={"call": "nope", "type": "x", "ts": 1, "src": "agent"}).status_code == 404


def test_websocket_receives_stamped_events(client):
    with client.websocket_connect("/ws") as ws:
        _start(client)
        assert ws.receive_json()["type"] == "call_started"


def test_snapshot_is_readable_and_closed(client):
    g = client.get("/graph").json()
    keys = {n["key"] for n in g["nodes"]}
    assert "Mandant:M002" in keys and "Paragraph:35a" in keys and len(keys) <= 250
    assert all(a in keys and b in keys for a, _, b in g["rels"])


def test_call_start_keeps_its_snapshot(client):
    _start(client)
    assert "Mandant:M002" in {n["key"] for n in client.get("/calls/t1/graph").json()["nodes"]}
    assert client.get("/calls/t1/audio").status_code == 404


def test_logged_call_writes_node_event(client):
    _start(client)
    r = client.post("/interaction", json={"mandant": "M002", "zusammenfassung": "Testanruf."}, headers={"X-Call-Id": "t1"})
    iid = r.json()["interaction_id"]
    try:
        w = [e for e in client.get("/calls/t1/events").json() if e["type"] == "node_written"][0]
        assert w["node"]["key"] == f"Interaction:{iid}"
        assert ["Mandant:M002", "CALLED", w["node"]["key"]] in w["rels"]
    finally:
        with GraphDatabase.driver(os.environ["NEO4J_URI"], auth=(os.environ["NEO4J_USERNAME"], os.environ["NEO4J_PASSWORD"])) as d:
            d.execute_query("MATCH (i:Interaction {id:$id}) DETACH DELETE i", id=iid, database_=os.environ.get("NEO4J_DATABASE"))


def test_websocket_refuses_foreign_web_pages(client):
    # Browsers don't apply CORS to WebSockets: a page from another site must not read the feed.
    from starlette.websockets import WebSocketDisconnect
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws", headers={"Origin": "https://evil.example"}) as ws:
            ws.receive_json()


def test_websocket_accepts_the_local_stage(client):
    with client.websocket_connect("/ws", headers={"Origin": "http://localhost:5173"}) as ws:
        _start(client)
        assert ws.receive_json()["type"] == "call_started"


def test_positions_round_trip(client):
    _start(client, "pos1")
    assert client.get("/calls/pos1/positions").status_code == 404
    layout = {"Mandant:M002": {"x": 12.5, "y": -40.0}, "Beleg:B004": {"x": 90, "y": 3}}
    assert client.put("/calls/pos1/positions", json=layout).status_code == 204
    assert client.get("/calls/pos1/positions").json() == layout


def test_positions_over_1mb_are_refused(client):
    _start(client, "pos2")
    big = "{" + ",".join(f'"Paragraph:{i}":{{"x":{i},"y":{i}}}' for i in range(60000)) + "}"
    assert len(big) > 1_500_000
    r = client.put("/calls/pos2/positions", content=big, headers={"Content-Type": "application/json"})
    assert r.status_code == 413
    assert client.get("/calls/pos2/positions").status_code == 404


def test_positions_must_be_an_object_of_points(client):
    _start(client, "pos3")
    assert client.put("/calls/pos3/positions", json=[1, 2]).status_code == 422
    assert client.put("/calls/pos3/positions", json={"a": {"x": "left"}}).status_code == 422


def test_positions_for_unknown_call_are_404(client):
    assert client.put("/calls/nope/positions", json={}).status_code == 404


def test_call_info_carries_the_audio_offset(client, tmp_path):
    _start(client, "info1")
    info = client.get("/calls/info1").json()
    assert info["call"] == "info1" and info["audio_started_ts"] is None
    (tmp_path / "info1" / "audio.json").write_text('{"started_ts": 1796676300.25}', encoding="utf-8")
    assert client.get("/calls/info1").json()["audio_started_ts"] == 1796676300.25


def test_snapshot_paragraphs_carry_their_spoken_name(client):
    nodes = {n["key"]: n for n in client.get("/graph").json()["nodes"]}
    assert nodes["Paragraph:35a"]["kurzname"] == "Handwerker- und haushaltsnahe Leistungen"
    assert "kurzname" not in nodes["Mandant:M002"]


def test_call_is_registered_before_its_snapshot_is_read(client, monkeypatch, tmp_path):
    """Events that arrive while the call_started snapshot query runs must not be lost."""
    import app.main as main
    import app.stage_routes as stage_routes

    seen = {}

    async def slow_snapshot(graph):
        seen["added"] = main.app.state.feed.add({"call": "race1", "type": "agent_state", "ts": time.time(), "src": "agent", "state": "speaking"})
        return {"nodes": [], "rels": []}

    monkeypatch.setattr(stage_routes, "snapshot", slow_snapshot)
    _start(client, "race1")
    assert seen["added"] is not None
    assert [e["type"] for e in client.get("/calls/race1/events").json()] == ["call_started", "agent_state"]
    assert client.get("/calls/race1/graph").json() == {"nodes": [], "rels": []}
