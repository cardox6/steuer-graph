"""steuer-graph API — fixed endpoints over parameterized Cypher.

Run:  uv run uvicorn app.main:app --reload
Docs: http://127.0.0.1:8000/docs

Besides answering the voice agent, the API keeps the event feed the talk's
stage is made from: when a request carries `X-Call-Id`, the query's timing and
the node keys of its answer are logged to that call (see app/feed.py).
"""

import asyncio
import json
import logging
import os
import time
from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from neo4j import AsyncGraphDatabase
from pydantic import BaseModel, ConfigDict

from app import queries
from app.feed import Feed, valid_call_id
from app.graphkeys import interaction_graph, missing_graph, status_graph, strip_private, why_graph

load_dotenv()
DATABASE = os.environ.get("NEO4J_DATABASE")
log = logging.getLogger("steuer-graph.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # One driver for the process lifetime; the driver pools connections itself.
    app.state.driver = AsyncGraphDatabase.driver(
        os.environ["NEO4J_URI"],
        auth=(os.environ["NEO4J_USERNAME"], os.environ["NEO4J_PASSWORD"]),
    )
    app.state.feed = Feed(Path(os.environ.get("RECORDINGS_DIR", "recordings")))
    await app.state.driver.verify_connectivity()
    yield
    await app.state.driver.close()


app = FastAPI(title="steuer-graph", lifespan=lifespan)


async def run(query: str, **params) -> list[dict]:
    result = await app.state.driver.execute_query(query, database_=DATABASE, **params)
    return [r.data() for r in result.records]


def _feed_call(request: Request) -> str | None:
    """The call this request belongs to, if it named a valid one."""
    call = request.headers.get("X-Call-Id")
    return call if valid_call_id(call) else None


async def run_traced(request: Request, endpoint: str, name: str, query: str, graph_fn: Callable, **params) -> list[dict]:
    """Run a fixed query; log its timing and node keys to the caller's call; strip private fields.

    Logging never fails the request: the voice path must not feel the feed.
    """
    t0 = time.time()
    result = await app.state.driver.execute_query(query, database_=DATABASE, **params)
    ms = round((time.time() - t0) * 1000)
    rows = [r.data() for r in result.records]
    call = _feed_call(request)
    if call:
        try:
            summary = result.summary
            server_ms = (summary.result_available_after or 0) + (summary.result_consumed_after or 0)
            base = {"call": call, "ts": t0, "src": "api", "endpoint": endpoint, "query": name,
                    "params": params, "ms": ms, "server_ms": server_ms}
            if endpoint == "interaction":
                if rows:
                    app.state.feed.add({**base, "type": "node_written", **interaction_graph(rows[0])})
            else:
                app.state.feed.add({**base, "type": "query", **graph_fn(rows)})
        except Exception:
            log.exception("feed: could not log %s for call %s", name, call)
    return [strip_private(r) for r in rows]


@app.get("/status/{mandant}")
async def status(mandant: str, request: Request):
    """Everything a status call needs: Fälle, Belege, Fristen, §§, letzte Anrufe."""
    rows = await run_traced(request, "status", "STATUS", queries.STATUS, status_graph, mandant=mandant)
    if not rows:
        raise HTTPException(404, f"Kein Mandant gefunden für: {mandant}")
    return rows[0]


@app.get("/missing/{mandant}")
async def missing(mandant: str, request: Request):
    """Only what's blocking the case: fehlende Belege plus zugehörige Fristen."""
    rows = await run_traced(request, "missing", "MISSING", queries.MISSING, missing_graph, mandant=mandant)
    return {"mandant": mandant, "offene_punkte": rows}


@app.get("/why/{paragraph}")
async def why(paragraph: str, request: Request):
    """Legal context for a paragraph: citations in/out and the cases it governs."""
    rows = await run_traced(request, "why", "WHY", queries.WHY, why_graph, paragraph=paragraph.lstrip("§ ").strip())
    if not rows:
        raise HTTPException(404, f"Paragraph nicht im Graph: {paragraph}")
    return rows[0]


class InteractionIn(BaseModel):
    mandant: str
    zusammenfassung: str


@app.post("/interaction", status_code=201)
async def log_interaction(body: InteractionIn, request: Request):
    """Persist a call summary as caller memory: Interaction node + CALLED edge."""
    rows = await run_traced(request, "interaction", "LOG_INTERACTION", queries.LOG_INTERACTION, None,
                            mandant=body.mandant, zusammenfassung=body.zusammenfassung)
    if not rows:
        raise HTTPException(404, f"Kein Mandant gefunden für: {body.mandant}")
    return rows[0]


# ---------------------------------------------------------------- stage feed


def _date_de(iso: str | None) -> str:
    return ".".join(reversed(iso.split("-"))) if iso else ""


async def snapshot() -> dict:
    """The graph the stage starts from (fixed query, see queries.SNAPSHOT)."""
    row = (await run(queries.SNAPSHOT))[0]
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


class EventIn(BaseModel):
    model_config = ConfigDict(extra="allow")
    call: str
    type: str
    ts: float
    src: str = "agent"


@app.post("/events", status_code=202)
async def post_event(event: EventIn):
    """Agent-side events (fire-and-forget from voice/feed.py)."""
    if not valid_call_id(event.call):
        raise HTTPException(400, "bad call id")
    data = event.model_dump()
    if event.type == "call_started":
        # Register first: the agent keeps sending while the snapshot query runs.
        app.state.feed.start_call(event.call, event.ts, provider=str(data.get("provider", "")))
        app.state.feed.save_graph(event.call, await snapshot())
        return {"ok": True}
    if app.state.feed.add(data) is None:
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


@app.websocket("/ws")
async def ws(socket: WebSocket):
    if not _local_origin(socket.headers.get("origin")):
        await socket.close(code=1008)  # policy violation: only the local stage may listen
        return
    await socket.accept()
    q = app.state.feed.subscribe()
    try:
        while True:
            await socket.send_json(await q.get())
    except (WebSocketDisconnect, RuntimeError, asyncio.CancelledError):
        pass
    finally:
        app.state.feed.unsubscribe(q)


@app.get("/graph")
async def graph():
    return await snapshot()


def _call_file(call: str, name: str) -> Path:
    if not valid_call_id(call):
        raise HTTPException(400, "bad call id")
    path = app.state.feed.path(call, name)
    if not path.exists():
        raise HTTPException(404, f"{name} not found for {call}")
    return path


@app.get("/calls")
async def calls():
    return app.state.feed.calls()


@app.get("/calls/{call}/events")
async def call_events(call: str):
    _call_file(call, "call.json")
    return app.state.feed.events(call)


@app.get("/calls/{call}/graph")
async def call_graph(call: str):
    return FileResponse(_call_file(call, "graph.json"), media_type="application/json")


@app.get("/calls/{call}/audio")
async def call_audio(call: str):
    return FileResponse(_call_file(call, "audio.ogg"), media_type="audio/ogg")


@app.get("/calls/{call}/subtitles")
async def call_subtitles(call: str):
    return FileResponse(_call_file(call, "subtitles.json"), media_type="application/json")


@app.get("/calls/{call}")
async def call_info(call: str):
    """call.json plus when the audio recording started (the replay's clock offset)."""
    info = json.loads(_call_file(call, "call.json").read_text(encoding="utf-8"))
    audio = app.state.feed.path(call, "audio.json")
    info["audio_started_ts"] = json.loads(audio.read_text(encoding="utf-8")).get("started_ts") if audio.exists() else None
    return info


POSITIONS_MAX_BYTES = 1_000_000


@app.get("/calls/{call}/positions")
async def get_positions(call: str):
    return FileResponse(_call_file(call, "positions.json"), media_type="application/json")


@app.put("/calls/{call}/positions", status_code=204)
async def put_positions(call: str, request: Request):
    """Store the node layout a rehearsal settled on, so every replay of the call looks the same."""
    _call_file(call, "call.json")  # 400 for a bad id, 404 for an unknown call
    if int(request.headers.get("content-length") or 0) > POSITIONS_MAX_BYTES:
        raise HTTPException(413, "positions too large")
    body = await request.body()
    if len(body) > POSITIONS_MAX_BYTES:
        raise HTTPException(413, "positions too large")
    try:
        layout = json.loads(body)
    except ValueError:
        raise HTTPException(422, "positions must be JSON")
    point = lambda p: isinstance(p, dict) and all(isinstance(p.get(k), (int, float)) and not isinstance(p.get(k), bool) for k in ("x", "y"))
    if not isinstance(layout, dict) or not all(isinstance(k, str) and point(p) for k, p in layout.items()):
        raise HTTPException(422, "positions must map node keys to {x, y}")
    tmp = app.state.feed.path(call, "positions.json.tmp")
    tmp.write_text(json.dumps({k: {"x": p["x"], "y": p["y"]} for k, p in layout.items()}), encoding="utf-8")
    tmp.replace(app.state.feed.path(call, "positions.json"))
