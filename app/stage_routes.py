"""The talk stage's routes: the event feed, its WebSocket, recordings and layouts.

Mounted only when STAGE_FEED is on (the default for this demo). An API that
serves only the voice agent, for example one deployed to Azure, turns it off
and so exposes none of these routes.
"""

import asyncio
import json
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse

from app import queries
from app.db import Graph, get_graph
from app.feed import Feed
from app.models import CallId, EventIn

router = APIRouter(tags=["stage"])


def get_feed(request: Request) -> Feed:
    return request.app.state.feed


def _date_de(iso: str | None) -> str:
    return ".".join(reversed(iso.split("-"))) if iso else ""


async def snapshot(graph: Graph) -> dict:
    """The graph the stage starts from (fixed query, see queries.SNAPSHOT)."""
    row = (await graph.read(queries.SNAPSHOT)).rows[0]
    nodes = []
    for n in row["nodes"]:
        datum = n.pop("datum", None)
        if n["label"] == "Frist":
            n["caption"] = f"{n['caption']} · {_date_de(datum)}"
        elif n["label"] == "Interaction":
            n["caption"] = _date_de(datum)
        for optional in ("status", "kurzname"):
            if n.get(optional) is None:
                n.pop(optional, None)
        nodes.append(n)
    return {"nodes": nodes, "rels": row["rels"]}


@router.post("/events", status_code=202)
async def post_event(event: EventIn, feed: Feed = Depends(get_feed), graph: Graph = Depends(get_graph)):
    """Agent-side events (fire-and-forget from voice/feed.py)."""
    data = event.model_dump()
    if event.type == "call_started":
        # Register first: the agent keeps sending while the snapshot query runs.
        if feed.start_call(event.call, event.ts, provider=str(data.get("provider", ""))) is not None:
            feed.save_graph(event.call, await snapshot(graph))
        return {"ok": True}
    if feed.add(data) is None:
        raise HTTPException(404, f"unknown call: {event.call}")
    return {"ok": True}


def _local_origin(origin: str | None) -> bool:
    """Browsers send Origin on WebSockets but apply no CORS to them, so check it here.

    No Origin means a non-browser client (tests, scripts) on this machine.
    """
    if origin is None:
        return True
    host = urlsplit(origin).hostname or ""
    return host in ("localhost", "127.0.0.1", "::1")


@router.websocket("/ws")
async def ws(socket: WebSocket):
    if not _local_origin(socket.headers.get("origin")):
        await socket.close(code=1008)  # policy violation: only the local stage may listen
        return
    await socket.accept()
    feed: Feed = socket.app.state.feed
    q = feed.subscribe()
    try:
        while True:
            await socket.send_json(await q.get())
    except (WebSocketDisconnect, RuntimeError, asyncio.CancelledError):
        pass
    finally:
        feed.unsubscribe(q)


@router.get("/graph")
async def graph_now(graph: Graph = Depends(get_graph)):
    return await snapshot(graph)


def _call_file(feed: Feed, call: str, name: str) -> Path:
    path = feed.path(call, name)
    if not path.exists():
        raise HTTPException(404, f"{name} not found for {call}")
    return path


@router.get("/calls")
async def calls(feed: Feed = Depends(get_feed)):
    return feed.calls()


@router.get("/calls/{call}/events")
async def call_events(call: CallId, feed: Feed = Depends(get_feed)):
    _call_file(feed, call, "call.json")
    return feed.events(call)


@router.get("/calls/{call}/graph")
async def call_graph(call: CallId, feed: Feed = Depends(get_feed)):
    return FileResponse(_call_file(feed, call, "graph.json"), media_type="application/json")


@router.get("/calls/{call}/audio")
async def call_audio(call: CallId, feed: Feed = Depends(get_feed)):
    return FileResponse(_call_file(feed, call, "audio.ogg"), media_type="audio/ogg")


@router.get("/calls/{call}/subtitles")
async def call_subtitles(call: CallId, feed: Feed = Depends(get_feed)):
    return FileResponse(_call_file(feed, call, "subtitles.json"), media_type="application/json")


@router.get("/calls/{call}")
async def call_info(call: CallId, feed: Feed = Depends(get_feed)):
    """call.json plus when the audio recording started (the replay's clock offset)."""
    info = json.loads(_call_file(feed, call, "call.json").read_text(encoding="utf-8"))
    audio = feed.path(call, "audio.json")
    info["audio_started_ts"] = json.loads(audio.read_text(encoding="utf-8")).get("started_ts") if audio.exists() else None
    return info


@router.get("/calls/{call}/positions")
async def get_positions(call: CallId, feed: Feed = Depends(get_feed)):
    return FileResponse(_call_file(feed, call, "positions.json"), media_type="application/json")


@router.put("/calls/{call}/positions", status_code=204)
async def put_positions(call: CallId, request: Request, feed: Feed = Depends(get_feed)):
    """Store the node layout a rehearsal settled on, so every replay of the call looks the same.

    The body-size limit (app/limits.py) has already refused anything over 1 MB.
    """
    _call_file(feed, call, "call.json")  # 404 for an unknown call
    try:
        layout = json.loads(await request.body())
    except ValueError:
        raise HTTPException(422, "positions must be JSON")
    point = lambda p: isinstance(p, dict) and all(isinstance(p.get(k), (int, float)) and not isinstance(p.get(k), bool) for k in ("x", "y"))
    if not isinstance(layout, dict) or not all(isinstance(k, str) and point(p) for k, p in layout.items()):
        raise HTTPException(422, "positions must map node keys to {x, y}")
    tmp = feed.path(call, "positions.json.tmp")
    tmp.write_text(json.dumps({k: {"x": p["x"], "y": p["y"]} for k, p in layout.items()}), encoding="utf-8")
    tmp.replace(feed.path(call, "positions.json"))
