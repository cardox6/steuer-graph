"""The API's one door to Neo4j.

Routes ask for a `Graph` through `Depends(get_graph)`, so tests can swap in a
fake without a database. Every read is routed as a read. A database that
cannot be reached raises `DatabaseUnavailable`, which the app answers with 503.
"""

import time
from dataclasses import dataclass, field
from typing import Any

from fastapi import Request
from neo4j import AsyncDriver, RoutingControl
from neo4j.exceptions import AuthError, ServiceUnavailable, SessionExpired


class DatabaseUnavailable(Exception):
    """Neo4j could not be reached (paused, deleted, network down, bad credentials)."""


@dataclass
class QueryResult:
    rows: list[dict[str, Any]]
    ms: int  # wall time as the API saw it, network included
    server_ms: int = 0  # time Neo4j reports for planning and streaming
    extra: dict[str, Any] = field(default_factory=dict)


class Graph:
    def __init__(self, driver: AsyncDriver, database: str | None) -> None:
        self.driver = driver
        self.database = database

    async def _run(self, query: str, routing: RoutingControl, params: dict[str, Any]) -> QueryResult:
        t0 = time.perf_counter()
        try:
            result = await self.driver.execute_query(query, params, database_=self.database, routing_=routing)
        except (ServiceUnavailable, SessionExpired, AuthError) as e:
            raise DatabaseUnavailable(str(e)) from e
        ms = round((time.perf_counter() - t0) * 1000)
        s = result.summary
        return QueryResult(
            rows=[r.data() for r in result.records],
            ms=ms,
            server_ms=(s.result_available_after or 0) + (s.result_consumed_after or 0),
        )

    async def read(self, query: str, **params: Any) -> QueryResult:
        return await self._run(query, RoutingControl.READ, params)

    async def write(self, query: str, **params: Any) -> QueryResult:
        return await self._run(query, RoutingControl.WRITE, params)

    async def ping(self) -> None:
        try:
            await self.driver.verify_connectivity()
        except (ServiceUnavailable, SessionExpired, AuthError, OSError) as e:
            raise DatabaseUnavailable(str(e)) from e


def get_graph(request: Request) -> Graph:
    return request.app.state.graph
