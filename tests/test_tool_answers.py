"""What Lena hears when the API refuses: an unknown name makes her ask the
caller to spell it, an unclear one asks for the full name, and anything else
makes her apologize and offer a callback."""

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


@pytest.mark.parametrize("tool", [agent.status_abfragen, agent.fehlende_belege, agent.letzte_anrufe_abfragen])
def test_an_unknown_name_makes_lena_ask_to_spell_it(monkeypatch, tool):
    """A misheard name ("Bögner" for "Brückner") is no outage: Lena asks again instead of offering a callback."""
    monkeypatch.setattr(agent.httpx, "AsyncClient", fake_client(status=404))
    assert asyncio.run(tool(FakeContext(), mandant="Jonas Bögner")) == agent.UNBEKANNT


def test_asking_to_spell_never_names_another_client():
    assert "buchstabieren" in agent.UNBEKANNT and "keine anderen" in agent.UNBEKANNT


def test_an_unknown_paragraph_is_still_a_plain_error(monkeypatch):
    monkeypatch.setattr(agent.httpx, "AsyncClient", fake_client(status=404))
    assert asyncio.run(agent.paragraph_erklaeren(FakeContext(), paragraph="999")) == agent.FEHLER


def test_logging_under_an_unknown_name_asks_to_spell_and_keeps_the_line_open(monkeypatch):
    monkeypatch.setattr(agent.httpx, "AsyncClient", fake_client(status=404))
    ctx = FakeContext()
    answer = asyncio.run(agent.anruf_protokollieren(ctx, mandant="Jonas Bögner", zusammenfassung="Status erfragt."))
    assert answer == agent.UNBEKANNT
    assert ctx.speech_handle.callbacks == []  # no hang-up: the summary is not saved yet


def test_a_saved_summary_still_ends_the_call(monkeypatch):
    monkeypatch.setattr(agent.httpx, "AsyncClient", fake_client(status=201))
    ctx = FakeContext()
    asyncio.run(agent.anruf_protokollieren(ctx, mandant="Jonas Brückner", zusammenfassung="Status erfragt."))
    assert len(ctx.speech_handle.callbacks) == 1
