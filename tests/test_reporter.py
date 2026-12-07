"""The agent reports its call to the feed without ever slowing the call down."""

import asyncio
import json
import re
import time
from datetime import datetime
from types import SimpleNamespace as NS

import httpx
import pytest

from tests.fakes import FakeContext, fake_client
from voice import agent
from voice.feed import Reporter, make_call_id, save_recording, session_event


def test_emit_returns_at_once_when_the_api_hangs():
    async def hang(*a, **kw):
        await asyncio.sleep(10)

    async def run():
        r = Reporter("c1", "http://x", post=hang)
        t0 = time.monotonic()
        r.emit("user_said", text="Hallo")
        dt = time.monotonic() - t0
        await r.aclose(timeout=0.05)
        return dt

    assert asyncio.run(run()) < 0.01


def test_emit_swallows_errors_and_warns_once(caplog):
    async def boom(*a, **kw):
        raise httpx.ConnectError("down")

    async def run():
        r = Reporter("c1", "http://x", post=boom)
        r.emit("a")
        r.emit("b")
        await r.aclose()

    asyncio.run(run())
    assert sum("feed" in m.lower() for m in caplog.messages) == 1


def test_emit_outside_an_event_loop_does_not_raise():
    Reporter("c1", "http://x", post=None).emit("a")


@pytest.mark.parametrize("name,ev,want", [
    ("user_input_transcribed", NS(transcript="Hallo", is_final=True), ("user_said", {"text": "Hallo"})),
    ("user_input_transcribed", NS(transcript="Hal", is_final=False), None),
    ("user_state_changed", NS(new_state="speaking", old_state="listening"), ("user_state", {"state": "speaking"})),
    ("agent_state_changed", NS(new_state="speaking", old_state="thinking"), ("agent_state", {"state": "speaking"})),
    ("conversation_item_added", NS(item=NS(type="message", role="assistant", text_content="Guten Tag")), ("agent_said", {"text": "Guten Tag"})),
    ("conversation_item_added", NS(item=NS(type="message", role="user", text_content="x")), None),
    ("metrics_collected", NS(metrics=NS(type="realtime_model_metrics", ttft=-1, duration=1.2, cancelled=False)),
     ("model_metrics", {"ttft_ms": None, "duration_ms": 1200, "cancelled": False})),
    ("metrics_collected", NS(metrics=NS(type="realtime_model_metrics", ttft=0.6104, duration=2.0, cancelled=True)),
     ("model_metrics", {"ttft_ms": 610, "duration_ms": 2000, "cancelled": True})),
    ("metrics_collected", NS(metrics=NS(type="tts_metrics")), None),
])
def test_session_event_mapping(name, ev, want):
    assert session_event(name, ev) == want


def test_call_id_is_safe_for_folders():
    cid = make_call_id("playground-Ab/c d:é" + "x" * 100, datetime(2026, 12, 9, 10, 15, 0))
    assert cid.startswith("20261209-101500-") and re.fullmatch(r"[A-Za-z0-9_-]{1,80}", cid)


def test_tools_report_start_and_done(monkeypatch):
    got = []
    ctx = FakeContext("c1")
    ctx.userdata.reporter = NS(emit=lambda t, **p: got.append((t, p)))
    monkeypatch.setattr(agent.httpx, "AsyncClient", fake_client())
    asyncio.run(agent.status_abfragen(ctx, mandant="M002"))
    assert got[0] == ("tool_started", {"tool": "status_abfragen", "args": {"mandant": "M002"}})
    assert got[1][0] == "tool_done" and got[1][1]["outcome"] == "ok" and got[1][1]["ms"] >= 0


def test_tool_timeout_is_reported(monkeypatch):
    got = []
    ctx = FakeContext("c1")
    ctx.userdata.reporter = NS(emit=lambda t, **p: got.append((t, p)))
    monkeypatch.setattr(agent, "TOOL_TIMEOUT_S", 0.05)
    monkeypatch.setattr(agent.httpx, "AsyncClient", fake_client(delay=5))
    asyncio.run(agent.status_abfragen(ctx, mandant="M002"))
    assert got[-1][0] == "tool_done" and got[-1][1]["outcome"] == "timeout"


def test_save_recording(tmp_path):
    src = tmp_path / "in.ogg"
    src.write_bytes(b"OggS")
    assert save_recording(NS(audio_recording_path=src, audio_recording_started_at=1000.0), tmp_path / "c1")
    assert (tmp_path / "c1" / "audio.ogg").read_bytes() == b"OggS"
    assert json.loads((tmp_path / "c1" / "audio.json").read_text())["started_ts"] == 1000.0
    assert save_recording(NS(audio_recording_path=None, audio_recording_started_at=None), tmp_path / "c2") is None
    assert not (tmp_path / "c2").exists()
