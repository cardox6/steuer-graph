"""Which client did the caller mean? One rule for every tool.

The voice layer passes what it heard: an id ("M002"), a full name, or part of
one ("Bruckner"). Matching by part of a name finds the right client when one
name fits, but a short or empty name fits many. The rule:

1. an exact id wins;
2. otherwise an exact name (after folding umlauts) wins, if only one client has it;
3. otherwise a partial match counts only when it is the only one.

No match is a 404. More than one is a 409: Lena then asks for the full name,
and never hears the other clients' names.
"""

from fastapi import HTTPException

from app import queries
from app.db import Graph, QueryResult

MIN_NAME_CHARS = 2


class Ambiguous(HTTPException):
    def __init__(self, heard: str) -> None:
        super().__init__(409, f"Mehrere Mandanten passen zu: {heard}")


def pick(candidates: list[dict], heard: str) -> str:
    """The one client id the rule allows, or raise 404/409."""
    for rule in ("by_id", "exact"):
        hits = [c for c in candidates if c.get(rule)]
        if len(hits) == 1:
            return hits[0]["id"]
        if len(hits) > 1:
            raise Ambiguous(heard)
    if len(candidates) == 1:
        return candidates[0]["id"]
    if not candidates:
        raise HTTPException(404, f"Kein Mandant gefunden für: {heard}")
    raise Ambiguous(heard)


async def resolve(graph: Graph, heard: str) -> tuple[str, QueryResult]:
    """The client id for what the caller said, and the lookup's result (for timing)."""
    if len(heard.strip()) < MIN_NAME_CHARS:
        raise HTTPException(422, f"Name zu kurz: {heard!r}")
    found = await graph.read(queries.RESOLVE_MANDANT, mandant=heard)
    return pick(found.rows, heard), found
