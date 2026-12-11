"""The API's contract with the voice agent, without a database.

A FakeGraph answers the fixed queries, so these tests pin what a caller can
trigger: which client a name resolves to, which status code each failure gets,
and that a refused request writes nothing.
"""

import time

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import queries
from app.db import get_graph
from app.feed import Feed
from app.main import create_app
from app.mandant import pick
from tests.fakes import FakeGraph
from tests.test_graphkeys import ROW

JONAS = {"id": "M002", "by_id": False, "exact": False}


def make_client(graph: FakeGraph, tmp_path=None, stage=False) -> TestClient:
    app = create_app(stage=stage)
    app.dependency_overrides[get_graph] = lambda: graph
    if stage:
        app.state.feed = Feed(tmp_path)
    return TestClient(app)  # no `with`: the lifespan, and with it a real driver, never starts


def private_keys(o) -> list[str]:
    """Every key starting with "_", at any depth."""
    if isinstance(o, dict):
        return [k for k in o if k.startswith("_")] + [k for v in o.values() for k in private_keys(v)]
    if isinstance(o, list):
        return [k for v in o for k in private_keys(v)]
    return []


def candidates(*rows):
    return {queries.RESOLVE_MANDANT: list(rows)}


# ------------------------------------------------------------ which client


def test_an_exact_id_wins_over_name_matches():
    assert pick([{"id": "M001", "by_id": False, "exact": False}, {"id": "M002", "by_id": True, "exact": False}], "M002") == "M002"


def test_an_exact_name_wins_over_partial_matches():
    rows = [{"id": "M011", "by_id": False, "exact": True}, {"id": "M013", "by_id": False, "exact": False}]
    assert pick(rows, "Petra Nowak") == "M011"


def test_one_partial_match_is_enough():
    assert pick([JONAS], "Bruckner") == "M002"


def test_no_match_is_404():
    with pytest.raises(HTTPException) as e:
        pick([], "Erika Mustermann")
    assert e.value.status_code == 404


@pytest.mark.parametrize("rows", [
    [{"id": "M001", "by_id": False, "exact": False}, {"id": "M002", "by_id": False, "exact": False}],
    [{"id": "M001", "by_id": False, "exact": True}, {"id": "M002", "by_id": False, "exact": True}],
])
def test_several_matches_are_409(rows):
    with pytest.raises(HTTPException) as e:
        pick(rows, "an")
    assert e.value.status_code == 409


# ------------------------------------------------------------ the routes


def test_status_answers_for_the_resolved_client_without_private_fields():
    g = FakeGraph({**candidates(JONAS), queries.STATUS: [ROW]})
    r = make_client(g).get("/status/Jonas Bruckner")
    assert r.status_code == 200, r.text
    assert ("read", queries.STATUS, {"mandant_id": "M002"}) in g.calls
    assert not private_keys(r.json())
    assert r.json()["faelle"][0]["belege"] == [{"art": "Handwerkerrechnung", "status": "fehlt"}]


@pytest.mark.parametrize("path", ["/status/an", "/missing/an"])
def test_a_name_that_fits_several_clients_is_409(path):
    g = FakeGraph(candidates(JONAS, {"id": "M006", "by_id": False, "exact": False}))
    assert make_client(g).get(path).status_code == 409
    assert [c[1] for c in g.calls] == [queries.RESOLVE_MANDANT]


def test_missing_for_an_unknown_client_is_404_not_an_empty_list():
    assert make_client(FakeGraph()).get("/missing/Erika Mustermann").status_code == 404


def test_missing_for_a_client_with_nothing_open_is_an_empty_list():
    r = make_client(FakeGraph(candidates(JONAS))).get("/missing/Jonas Bruckner")
    assert r.status_code == 200 and r.json() == {"mandant": "Jonas Bruckner", "offene_punkte": []}


@pytest.mark.parametrize("mandant", ["", " ", "a", "  b  "])
def test_a_summary_for_no_name_is_refused_and_writes_nothing(mandant):
    g = FakeGraph(candidates(JONAS))
    r = make_client(g).post("/interaction", json={"mandant": mandant, "zusammenfassung": "x"})
    assert r.status_code == 422
    assert g.calls == []


def test_a_summary_for_an_ambiguous_name_writes_nothing():
    g = FakeGraph(candidates(JONAS, {"id": "M006", "by_id": False, "exact": False}))
    r = make_client(g).post("/interaction", json={"mandant": "an", "zusammenfassung": "Testanruf."})
    assert r.status_code == 409
    assert g.writes() == []


def test_a_summary_is_written_once_for_the_resolved_client():
    saved = {"mandant_id": "M002", "interaction_id": "abc", "datum": "2026-12-10T10:00:00Z"}
    g = FakeGraph({**candidates(JONAS), queries.LOG_INTERACTION: [saved]})
    r = make_client(g).post("/interaction", json={"mandant": "Jonas Bruckner", "zusammenfassung": "Testanruf."})
    assert r.status_code == 201 and r.json() == saved
    assert g.writes() == [("write", queries.LOG_INTERACTION, {"mandant_id": "M002", "zusammenfassung": "Testanruf."})]


def test_reads_are_routed_as_reads():
    g = FakeGraph({**candidates(JONAS), queries.STATUS: [ROW]})
    make_client(g).get("/status/M002")
    assert {kind for kind, *_ in g.calls} == {"read"}


@pytest.mark.parametrize("spoken", ["35a", "§ 35a", "§35A", " 35 a "])
def test_paragraph_numbers_are_read_however_they_were_written(spoken):
    g = FakeGraph({queries.WHY: [{"paragraph": "35a", "titel": "Steuerermäßigung"}]})
    r = make_client(g).get(f"/why/{spoken}")
    assert r.status_code == 200, r.text
    assert g.calls == [("read", queries.WHY, {"paragraph": "35a"})]


@pytest.mark.parametrize("spoken", ["neun", "35ab", "1234", "x"])
def test_a_paragraph_that_is_no_number_is_422(spoken):
    g = FakeGraph()
    assert make_client(g).get(f"/why/{spoken}").status_code == 422
    assert g.calls == []


# ------------------------------------------------------------ operations


def test_a_paused_database_is_503_with_retry_after():
    r = make_client(FakeGraph(down=True)).get("/status/M002")
    assert r.status_code == 503
    assert r.headers["retry-after"] == "10"
    assert r.json() == {"detail": "Datenbank nicht erreichbar"}


def test_health_reports_the_database():
    assert make_client(FakeGraph()).get("/health").json() == {"status": "ok", "database": "reachable"}
    down = make_client(FakeGraph(down=True)).get("/health")
    assert down.status_code == 503 and down.json()["database"] == "unreachable"


def test_bodies_over_one_megabyte_are_413_before_parsing():
    g = FakeGraph(candidates(JONAS))
    r = make_client(g).post("/interaction", content=b"{" + b" " * 1_000_001 + b"}",
                            headers={"content-type": "application/json"})
    assert r.status_code == 413
    assert g.calls == []


def test_without_the_stage_no_stage_route_exists():
    c = make_client(FakeGraph())
    for method, path in [("post", "/events"), ("get", "/calls"), ("get", "/graph"), ("get", "/calls/c1/events")]:
        assert getattr(c, method)(path).status_code in (404, 405), path


def test_a_bad_call_id_is_422_like_any_other_bad_input(tmp_path):
    c = make_client(FakeGraph(), tmp_path, stage=True)
    assert c.get("/calls/bad id!/events").status_code == 422
    assert c.post("/events", json={"call": "../x", "type": "call_started", "ts": 1.0}).status_code == 422


def test_a_traced_query_logs_both_round_trips_to_the_call(tmp_path):
    g = FakeGraph({**candidates(JONAS), queries.STATUS: [ROW]})
    c = make_client(g, tmp_path, stage=True)
    c.app.state.feed.start_call("c1", time.time())
    c.get("/status/Jonas Bruckner", headers={"X-Call-Id": "c1"})
    query = [e for e in c.app.state.feed.events("c1") if e["type"] == "query"][0]
    assert query["ms"] == 10 and query["params"] == {"mandant": "Jonas Bruckner"}
    assert "Beleg:B004" in query["nodes"]


@pytest.mark.parametrize("device", ["NUL", "com1"])
def test_a_windows_device_name_is_422_not_a_crash(tmp_path, device):
    c = make_client(FakeGraph(), tmp_path, stage=True)
    assert c.get(f"/calls/{device}/events").status_code == 422
    assert c.post("/events", json={"call": device, "type": "call_started", "ts": 1.0}).status_code == 422


def test_a_repeated_call_started_keeps_the_first_snapshot(tmp_path):
    g = FakeGraph({queries.SNAPSHOT: [{"nodes": [], "rels": []}]})
    c = make_client(g, tmp_path, stage=True)
    for ts in (1.0, 2.0):
        assert c.post("/events", json={"call": "c1", "type": "call_started", "ts": ts}).status_code == 202
    assert [q for _, q, _ in g.calls].count(queries.SNAPSHOT) == 1
    assert [e["type"] for e in c.get("/calls/c1/events").json()] == ["call_started"]
