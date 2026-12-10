"""December timeline and the "post arrives" step between the two recorded calls.

Runs against the Aura instance in .env, like test_interaction.py. Never calls
reset_demo.main(): that deletes rehearsal calls.
"""

import os

import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from neo4j import GraphDatabase

from app.main import app
from scripts import post_arrives, reset_demo

pytestmark = pytest.mark.aura


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _status(client):
    return client.get("/status/M002").json()


def _belege(client):
    return {b["art"]: b["status"] for b in _status(client)["faelle"][0]["belege"]}


def test_status_shows_real_december_deadlines(client):
    fristen = {f["art"]: f["datum"] for f in _status(client)["faelle"][0]["fristen"]}
    assert fristen == {"Abgabefrist ESt 2025": "2027-03-01", "Belege an Kanzlei": "2027-01-15"}


def test_jonas_seeded_calls_are_in_recent_weeks():
    # Straight from the graph: /status shows only the newest three calls, and
    # rehearsal calls would push the seeded ones out of that window.
    load_dotenv()
    with GraphDatabase.driver(
        os.environ["NEO4J_URI"], auth=(os.environ["NEO4J_USERNAME"], os.environ["NEO4J_PASSWORD"])
    ) as d:
        recs = d.execute_query(
            "MATCH (:Mandant {id:'M002'})-[:CALLED]->(i:Interaction) WHERE i.id STARTS WITH 'I' "
            "RETURN toString(date(i.datum)) AS d ORDER BY d DESC",
            database_=os.environ.get("NEO4J_DATABASE"),
        ).records
    assert [r["d"] for r in recs] == ["2026-11-27", "2026-11-16"]


def test_post_arrives_flips_only_the_invoice_and_reset_undoes_it(client):
    post_arrives.main()
    try:
        assert _belege(client) == {
            "Lohnsteuerbescheinigung": "vorhanden",
            "Handwerkerrechnung": "vorhanden",
            "Nachweis Fahrtkosten": "fehlt",
        }
    finally:
        reset_demo.reset_post()
    assert _belege(client)["Handwerkerrechnung"] == "fehlt"
