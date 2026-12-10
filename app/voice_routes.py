"""The four routes the voice agent calls: fixed, parameterized Cypher only.

No text2cypher: the agent picks a tool, the tool maps to one route, and what the
caller said only ever reaches Neo4j as a parameter.
"""

import logging
import re
import time
from dataclasses import dataclass
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request

from app import queries
from app.db import Graph, QueryResult, get_graph
from app.feed import Feed, valid_call_id
from app.graphkeys import interaction_graph, missing_graph, status_graph, why_graph
from app.mandant import resolve
from app.models import InteractionIn, InteractionOut, MandantName, MissingOut, ParagraphNr, StatusOut, WhyOut

log = logging.getLogger("steuer-graph.api")
router = APIRouter(tags=["voice"])

PARAGRAPH = re.compile(r"^\d{1,3}[a-z]?$")


@dataclass
class Trace:
    """Logs a route's queries to the call named in X-Call-Id, for the stage.

    Logging never fails the request: the voice path must not feel the feed.
    """

    feed: Feed | None
    call: str | None

    def log(self, ts: float, endpoint: str, name: str, params: dict[str, Any],
            results: list[QueryResult], payload: dict[str, Any], type: str = "query") -> None:
        if self.feed is None or self.call is None:
            return
        try:
            self.feed.add({
                "call": self.call, "type": type, "ts": ts, "src": "api", "endpoint": endpoint, "query": name,
                "params": params, "ms": sum(r.ms for r in results), "server_ms": sum(r.server_ms for r in results),
                **payload,
            })
        except Exception:
            log.exception("feed: could not log %s for call %s", name, self.call)


def get_trace(request: Request, x_call_id: str | None = Header(None)) -> Trace:
    return Trace(getattr(request.app.state, "feed", None), x_call_id if valid_call_id(x_call_id) else None)


@router.get("/status/{mandant}", response_model=StatusOut, responses={404: {}, 409: {}})
async def status(mandant: MandantName, graph: Graph = Depends(get_graph), trace: Trace = Depends(get_trace)):
    """Everything a status call needs: Fälle, Belege, Fristen, §§, letzte Anrufe."""
    ts = time.time()
    mandant_id, found = await resolve(graph, mandant)
    res = await graph.read(queries.STATUS, mandant_id=mandant_id)
    trace.log(ts, "status", "STATUS", {"mandant": mandant}, [found, res], status_graph(res.rows))
    if not res.rows:
        raise HTTPException(404, f"Kein Mandant gefunden für: {mandant}")
    return res.rows[0]


@router.get("/missing/{mandant}", response_model=MissingOut, responses={404: {}, 409: {}})
async def missing(mandant: MandantName, graph: Graph = Depends(get_graph), trace: Trace = Depends(get_trace)):
    """Only what blocks the case: fehlende Belege plus the deadlines that go with them."""
    ts = time.time()
    mandant_id, found = await resolve(graph, mandant)
    res = await graph.read(queries.MISSING, mandant_id=mandant_id)
    trace.log(ts, "missing", "MISSING", {"mandant": mandant}, [found, res], missing_graph(res.rows))
    return {"mandant": mandant, "offene_punkte": res.rows}


@router.get("/why/{paragraph}", response_model=WhyOut, responses={404: {}})
async def why(paragraph: ParagraphNr, graph: Graph = Depends(get_graph), trace: Trace = Depends(get_trace)):
    """Legal context for a paragraph: citations in and out, and the cases it governs."""
    nr = re.sub(r"[§\s]", "", paragraph).lower()
    if not PARAGRAPH.fullmatch(nr):
        raise HTTPException(422, f"Keine Paragraphennummer: {paragraph!r}")
    ts = time.time()
    res = await graph.read(queries.WHY, paragraph=nr)
    trace.log(ts, "why", "WHY", {"paragraph": nr}, [res], why_graph(res.rows))
    if not res.rows:
        raise HTTPException(404, f"Paragraph nicht im Graph: {paragraph}")
    return res.rows[0]


@router.post("/interaction", status_code=201, response_model=InteractionOut, responses={404: {}, 409: {}})
async def log_interaction(body: InteractionIn, graph: Graph = Depends(get_graph), trace: Trace = Depends(get_trace)):
    """Keep a call summary as the caller's memory: one Interaction node and a CALLED edge."""
    ts = time.time()
    mandant_id, found = await resolve(graph, body.mandant)
    res = await graph.write(queries.LOG_INTERACTION, mandant_id=mandant_id, zusammenfassung=body.zusammenfassung)
    if not res.rows:
        raise HTTPException(404, f"Kein Mandant gefunden für: {body.mandant}")
    trace.log(ts, "interaction", "LOG_INTERACTION", {"mandant": body.mandant, "zusammenfassung": body.zusammenfassung},
              [found, res], interaction_graph(res.rows[0]), type="node_written")
    return res.rows[0]
