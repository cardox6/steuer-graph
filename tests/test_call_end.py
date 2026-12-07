"""The call ends in code once the goodbye after anruf_protokollieren has played,
instead of relying on the model to call a hang-up tool (gpt-realtime-mini said
"Nun wird das Gespräch beendet" and never hung up)."""

import asyncio

import pytest

from tests.fakes import FakeContext, fake_client
from voice import agent


@pytest.mark.parametrize("status", [201, 500])
def test_call_ends_after_goodbye_whether_or_not_saving_worked(monkeypatch, job, status):
    monkeypatch.setattr(agent.httpx, "AsyncClient", fake_client(status))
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
