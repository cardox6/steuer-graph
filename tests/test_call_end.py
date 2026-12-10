"""The call ends in code once the goodbye after anruf_protokollieren has played,
instead of relying on the model to call a hang-up tool (gpt-realtime-mini said
"Nun wird das Gespräch beendet" and never hung up)."""

import asyncio

import httpx
import pytest

from voice import agent


class FakeSpeech:
    def __init__(self):
        self.callbacks = []

    def add_done_callback(self, cb):
        self.callbacks.append(cb)


class FakeContext:
    def __init__(self):
        self.speech_handle = FakeSpeech()


class FakeJob:
    def __init__(self):
        self.reasons = []

    def shutdown(self, reason=""):
        self.reasons.append(reason)


def _fake_client(status: int):
    class FakeClient:
        def __init__(self, *a, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def post(self, url, json):
            return httpx.Response(status, request=httpx.Request("POST", url))

    return FakeClient


@pytest.fixture()
def job(monkeypatch):
    j = FakeJob()
    monkeypatch.setattr(agent, "get_job_context", lambda: j)
    return j


@pytest.mark.parametrize("status", [201, 500])
def test_call_ends_after_goodbye_whether_or_not_saving_worked(monkeypatch, job, status):
    monkeypatch.setattr(agent.httpx, "AsyncClient", _fake_client(status))
    ctx = FakeContext()

    result = asyncio.run(agent.anruf_protokollieren(ctx, mandant="M002", zusammenfassung="Test."))

    assert result.startswith("[STEUERUNG")
    assert job.reasons == []  # not before the goodbye has played
    assert len(ctx.speech_handle.callbacks) == 1
    ctx.speech_handle.callbacks[0](ctx.speech_handle)  # turn incl. goodbye finished playing
    assert job.reasons == ["Gespräch beendet"]


def test_no_hangup_tool_left_for_the_model():
    names = [t.info.name for t in agent.TOOLS]
    assert "auflegen" not in names
    assert "anruf_protokollieren" in names
    assert "auflegen" not in agent.INSTRUCTIONS
