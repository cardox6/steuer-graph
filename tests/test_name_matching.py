"""Spoken names reach the API without umlauts ("Bruckner") or spelled out
("Brueckner"); both must still find Jonas Brückner (M002). Runs against the
Aura instance in .env, like test_interaction.py; cleans up what it writes."""

import os

import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from neo4j import GraphDatabase

from app.main import app

load_dotenv()
pytestmark = pytest.mark.aura


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.mark.parametrize("spoken", ["Jonas Brückner", "Jonas Bruckner", "jonas brueckner", "BRUCKNER"])
def test_status_finds_client_however_the_umlaut_was_heard(client, spoken):
    resp = client.get(f"/status/{spoken}")
    assert resp.status_code == 200, resp.text
    assert resp.json()["mandant_id"] == "M002"


def test_missing_finds_client_without_umlaut(client):
    rows = client.get("/missing/Jonas Bruckner").json()["offene_punkte"]
    assert {r["name"] for r in rows} == {"Jonas Brückner"}


def test_interaction_saved_for_name_without_umlaut(client):
    resp = client.post("/interaction", json={"mandant": "Jonas Bruckner", "zusammenfassung": "Testanruf ohne Umlaut."})
    assert resp.status_code == 201, resp.text
    assert resp.json()["mandant_id"] == "M002"
    with GraphDatabase.driver(
        os.environ["NEO4J_URI"], auth=(os.environ["NEO4J_USERNAME"], os.environ["NEO4J_PASSWORD"])
    ) as d:
        d.execute_query(
            "MATCH (i:Interaction {id: $id}) DETACH DELETE i",
            id=resp.json()["interaction_id"], database_=os.environ.get("NEO4J_DATABASE"),
        )


def test_unknown_name_is_still_404(client):
    assert client.get("/status/Erika Mustermann").status_code == 404
