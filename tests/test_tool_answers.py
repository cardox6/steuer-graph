"""What Lena hears when the API refuses: an unclear name makes her ask for the
full name; anything else makes her apologize and offer a callback."""

import asyncio

import pytest

from tests.fakes import FakeContext, fake_client
from voice import agent


@pytest.mark.parametrize("status", [409, 422])
@pytest.mark.parametrize("tool", [agent.status_abfragen, agent.fehlende_belege, agent.letzte_anrufe_abfragen])
def test_an_unclear_name_makes_lena_ask_for_the_full_name(monkeypatch, tool, status):
    monkeypatch.setattr(agent.httpx, "AsyncClient", fake_client(status=status))
    assert asyncio.run(tool(FakeContext(), mandant="an")) == agent.UNKLAR


def test_an_unclear_name_never_names_another_client():
    assert "vollständigen Namen" in agent.UNKLAR and "keine anderen" in agent.UNKLAR


def test_a_paragraph_that_is_no_number_is_a_plain_error(monkeypatch):
    monkeypatch.setattr(agent.httpx, "AsyncClient", fake_client(status=422))
    assert asyncio.run(agent.paragraph_erklaeren(FakeContext(), paragraph="neun")) == agent.FEHLER


def test_a_database_outage_is_a_plain_error(monkeypatch):
    monkeypatch.setattr(agent.httpx, "AsyncClient", fake_client(status=503))
    assert asyncio.run(agent.status_abfragen(FakeContext(), mandant="Jonas Brückner")) == agent.FEHLER
