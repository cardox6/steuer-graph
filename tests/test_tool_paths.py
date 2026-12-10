"""A tool argument is one path segment: whatever the model passes, the request
stays on that tool's own route and cannot climb to /calls, /graph or /ws."""

import asyncio
from urllib.parse import unquote

import httpx
import pytest

from tests.fakes import FakeContext
from voice import agent


def recording_client(paths):
    """An AsyncClient stand-in that records the path httpx would really send."""

    class Client:
        def __init__(self, *a, **kw):
            pass

        async def aclose(self):
            pass

        async def get(self, url, **kw):
            paths.append(httpx.URL(url).raw_path.decode())
            return httpx.Response(404, request=httpx.Request("GET", url))

    return Client


TOOLS = [
    (agent.status_abfragen, "mandant", "/status/"),
    (agent.fehlende_belege, "mandant", "/missing/"),
    (agent.paragraph_erklaeren, "paragraph", "/why/"),
    (agent.letzte_anrufe_abfragen, "mandant", "/status/"),
]
HOSTILE = ["../calls/c9/events", "../../graph", "x/../../calls", "M002?x=1", "M002#frag", "..", "a/b"]


@pytest.mark.parametrize("tool,arg,prefix", TOOLS)
@pytest.mark.parametrize("value", HOSTILE)
def test_argument_cannot_leave_its_route(monkeypatch, tool, arg, prefix, value):
    paths = []
    monkeypatch.setattr(agent.httpx, "AsyncClient", recording_client(paths))
    asyncio.run(tool(FakeContext(), **{arg: value}))
    assert len(paths) == 1
    path = paths[0]
    assert path.startswith(prefix)
    rest = path[len(prefix):]
    assert "/" not in rest and "?" not in rest and "#" not in rest
    assert unquote(rest) == value


def test_plain_name_still_reaches_the_api_as_spoken(monkeypatch):
    paths = []
    monkeypatch.setattr(agent.httpx, "AsyncClient", recording_client(paths))
    asyncio.run(agent.status_abfragen(FakeContext(), mandant="Jonas Brückner"))
    assert unquote(paths[0]) == "/status/Jonas Brückner"
