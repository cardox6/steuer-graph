"""Reports a running call to the API's event feed, for the talk's stage.

Everything here is fire-and-forget: `Reporter.emit` queues the event and
returns at once, and a feed that is down or slow is logged once per call and
otherwise ignored. The voice path never waits on it.
"""

import asyncio
import json
import logging
import re
import shutil
import time
from datetime import datetime
from pathlib import Path

import httpx

log = logging.getLogger("steuer-graph.feed")

POST_TIMEOUT_S = 1.0


def make_call_id(room: str, now: datetime) -> str:
    """'<yyyymmdd-hhmmss>-<room slug>', always a valid folder name (≤ 80 chars)."""
    slug = re.sub(r"[^A-Za-z0-9_-]+", "-", room).strip("-") or "call"
    return f"{now:%Y%m%d-%H%M%S}-{slug}"[:80].rstrip("-")


class Reporter:
    """Sends a call's events to the feed, in order, one at a time, from one background task.

    `emit` only puts the event on a queue. The sender owns one HTTP client for the
    whole call, built in a worker thread: an httpx client costs ~300 ms of
    synchronous SSL setup, which on this loop would freeze Lena's audio. Sending in
    order also means call_started reaches the API before any event of its call.
    """

    QUEUE_MAX = 1000

    def __init__(self, call_id: str, api_base: str, post=None) -> None:
        self.call_id = call_id
        self.url = f"{api_base}/events"
        self._post = post or self._http_post
        self._queue: asyncio.Queue | None = None
        self._sender: asyncio.Task | None = None
        self._client: httpx.AsyncClient | None = None
        self._warned = False

    def emit(self, type: str, **payload) -> None:
        event = {"call": self.call_id, "type": type, "ts": time.time(), "src": "agent", **payload}
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return  # no event loop (e.g. a shutdown path): drop the event
        if self._queue is None:
            self._queue = asyncio.Queue(self.QUEUE_MAX)
            self._sender = loop.create_task(self._drain())
        try:
            self._queue.put_nowait(event)
        except asyncio.QueueFull:
            self._warn("queue full, dropping events")

    async def _http_post(self, url: str, json: dict, timeout: float) -> None:
        if self._client is None:
            self._client = await asyncio.to_thread(httpx.AsyncClient, timeout=timeout)
        (await self._client.post(url, json=json)).raise_for_status()

    async def _drain(self) -> None:
        assert self._queue is not None
        while True:
            event = await self._queue.get()
            try:
                await asyncio.wait_for(self._post(self.url, json=event, timeout=POST_TIMEOUT_S), POST_TIMEOUT_S)
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001 — the feed must never break the call
                self._warn(str(e) or type(e).__name__)
            finally:
                self._queue.task_done()

    def _warn(self, reason: str) -> None:
        if not self._warned:
            self._warned = True
            log.warning("Event feed unreachable for call %s: %s", self.call_id, reason)

    async def aclose(self, timeout: float = 2.0) -> None:
        """Give queued events up to `timeout` to go out, then stop the sender and close the client."""
        if self._queue is not None:
            try:
                await asyncio.wait_for(self._queue.join(), timeout)
            except TimeoutError:
                pass
        if self._sender is not None:
            self._sender.cancel()
            try:
                await self._sender
            except asyncio.CancelledError:
                pass
        if self._client is not None:
            await self._client.aclose()
            self._client = None


def session_event(name: str, ev) -> tuple[str, dict] | None:
    """Map a LiveKit AgentSession event to a feed event, or None to skip it."""
    if name == "user_state_changed":
        return "user_state", {"state": str(ev.new_state)}
    if name == "agent_state_changed":
        return "agent_state", {"state": str(ev.new_state)}
    if name == "user_input_transcribed":
        return ("user_said", {"text": ev.transcript}) if ev.is_final else None
    if name == "conversation_item_added":
        item = ev.item
        if getattr(item, "type", None) == "message" and getattr(item, "role", None) == "assistant":
            text = item.text_content
            return ("agent_said", {"text": text}) if text else None
        return None
    if name == "metrics_collected":
        m = ev.metrics
        if getattr(m, "type", None) != "realtime_model_metrics":
            return None
        return "model_metrics", {
            "ttft_ms": round(m.ttft * 1000) if m.ttft >= 0 else None,
            "duration_ms": round(m.duration * 1000),
            "cancelled": bool(m.cancelled),
        }
    return None


SESSION_EVENTS = ("user_state_changed", "agent_state_changed", "user_input_transcribed",
                  "conversation_item_added", "metrics_collected")


def attach(session, reporter: Reporter) -> None:
    """Forward the session's events to the feed; `close` becomes call_ended."""
    for name in SESSION_EVENTS:
        def handler(ev, name=name):
            mapped = session_event(name, ev)
            if mapped:
                reporter.emit(mapped[0], **mapped[1])
        session.on(name, handler)
    session.on("close", lambda ev: reporter.emit("call_ended"))


def save_recording(report, dest: Path) -> Path | None:
    """Copy LiveKit's stereo call recording next to the event log, with its start time."""
    src = report.audio_recording_path
    if not src or not Path(src).exists():
        return None
    dest.mkdir(parents=True, exist_ok=True)
    out = dest / "audio.ogg"
    shutil.copyfile(src, out)
    (dest / "audio.json").write_text(json.dumps({"started_ts": report.audio_recording_started_at}), encoding="utf-8")
    return out
