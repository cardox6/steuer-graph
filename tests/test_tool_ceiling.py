"""Caller-facing tools give up after 8 seconds with a spoken fallback, and the
call id travels to the API so its query events land in the right call log."""

import asyncio
import time

from tests.fakes import FakeContext, fake_client
from voice import agent


def test_slow_read_answers_zeitlimit_within_the_ceiling(monkeypatch):
    monkeypatch.setattr(agent, "TOOL_TIMEOUT_S", 0.05)
    monkeypatch.setattr(agent.httpx, "AsyncClient", fake_client(delay=5))
    t0 = time.monotonic()
    assert asyncio.run(agent.status_abfragen(FakeContext(), mandant="M002")) == agent.ZEITLIMIT
    assert time.monotonic() - t0 < 1.0


def test_slow_memory_read_answers_zeitlimit(monkeypatch):
    monkeypatch.setattr(agent, "TOOL_TIMEOUT_S", 0.05)
    monkeypatch.setattr(agent.httpx, "AsyncClient", fake_client(delay=5))
    assert asyncio.run(agent.letzte_anrufe_abfragen(FakeContext(), mandant="M002")) == agent.ZEITLIMIT


def test_slow_save_takes_failure_branch_and_still_hangs_up(monkeypatch, job):
    monkeypatch.setattr(agent, "TOOL_TIMEOUT_S", 0.05)
    monkeypatch.setattr(agent.httpx, "AsyncClient", fake_client(status=201, delay=5))
    ctx = FakeContext()
    out = asyncio.run(agent.anruf_protokollieren(ctx, mandant="M002", zusammenfassung="x"))
    assert "fehlgeschlagen" in out and len(ctx.speech_handle.callbacks) == 1


def test_call_id_travels_as_header(monkeypatch):
    seen = []
    monkeypatch.setattr(agent.httpx, "AsyncClient", fake_client(seen=seen))
    asyncio.run(agent.fehlende_belege(FakeContext("c1"), mandant="M002"))
    assert seen == [{"X-Call-Id": "c1"}]


def test_no_header_without_call_id(monkeypatch):
    seen = []
    monkeypatch.setattr(agent.httpx, "AsyncClient", fake_client(seen=seen))
    asyncio.run(agent.fehlende_belege(FakeContext(), mandant="M002"))
    assert seen in ([None], [{}])
