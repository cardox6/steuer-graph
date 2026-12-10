"""steuer-graph API: fixed endpoints over parameterized Cypher.

Run:  uv run uvicorn app.main:app --reload
Docs: http://127.0.0.1:8000/docs

Two routers: the voice routes the agent calls (app/voice_routes.py), and the
stage's event feed and recordings (app/stage_routes.py), which STAGE_FEED=0
leaves out. When a voice request carries `X-Call-Id`, its query timing and the
node keys of its answer are logged to that call for the stage (app/feed.py).

The API binds to 127.0.0.1 and has no authentication: its only clients, the
agent and the stage, run on the same machine. See README "Security" before
exposing it anywhere else.
"""

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from neo4j import AsyncGraphDatabase

from app import stage_routes, voice_routes
from app.db import DatabaseUnavailable, Graph, get_graph
from app.feed import Feed
from app.limits import BodyLimit
from app.models import Health

log = logging.getLogger("steuer-graph.api")


def _on(name: str, default: str = "1") -> bool:
    return os.environ.get(name, default).strip().lower() not in ("0", "false", "no", "off", "")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # One driver for the process lifetime; the driver pools connections itself.
    driver = AsyncGraphDatabase.driver(
        os.environ["NEO4J_URI"],
        auth=(os.environ["NEO4J_USERNAME"], os.environ["NEO4J_PASSWORD"]),
    )
    app.state.graph = Graph(driver, os.environ.get("NEO4J_DATABASE"))
    if app.state.stage:
        app.state.feed = Feed(Path(os.environ.get("RECORDINGS_DIR", "recordings")))
    try:
        await app.state.graph.ping()
    except DatabaseUnavailable as e:
        # Start anyway: /health says what is wrong, and the API recovers once Neo4j is back.
        log.warning("Neo4j is not reachable at startup: %s", e)
    yield
    await driver.close()


def create_app(stage: bool | None = None) -> FastAPI:
    load_dotenv()
    app = FastAPI(
        title="steuer-graph",
        summary="Fixed Cypher endpoints for a German tax-firm voice agent, plus the talk stage's event feed.",
        lifespan=lifespan,
    )
    app.state.stage = _on("STAGE_FEED") if stage is None else stage
    app.add_middleware(BodyLimit)

    @app.exception_handler(DatabaseUnavailable)
    async def database_unavailable(request: Request, exc: DatabaseUnavailable):
        log.error("Neo4j unavailable during %s %s: %s", request.method, request.url.path, exc)
        return JSONResponse({"detail": "Datenbank nicht erreichbar"}, status_code=503, headers={"Retry-After": "10"})

    @app.get("/health", response_model=Health, tags=["ops"], responses={503: {"model": Health}})
    async def health(graph: Graph = Depends(get_graph)):
        """Liveness and readiness in one: 200 when Neo4j answers, 503 when it does not."""
        try:
            await graph.ping()
        except DatabaseUnavailable:
            return JSONResponse({"status": "degraded", "database": "unreachable"}, status_code=503)
        return {"status": "ok", "database": "reachable"}

    app.include_router(voice_routes.router)
    if app.state.stage:
        app.include_router(stage_routes.router)
    return app


app = create_app()
