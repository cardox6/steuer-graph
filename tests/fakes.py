"""Fakes for the voice tools: a RunContext stand-in and an httpx client stand-in."""

import asyncio

import httpx


class FakeSpeech:
    def __init__(self):
        self.callbacks = []

    def add_done_callback(self, cb):
        self.callbacks.append(cb)


class FakeContext:
    """What the tools use from RunContext: userdata (CallState) and speech_handle."""

    def __init__(self, call_id=None):
        from voice.agent import CallState

        self.userdata = CallState(call_id=call_id)
        self.speech_handle = FakeSpeech()


class FakeJob:
    def __init__(self):
        self.reasons = []

    def shutdown(self, reason=""):
        self.reasons.append(reason)


def fake_client(status=200, delay=0.0, seen=None, body=b"{}", sent=None):
    """An httpx.AsyncClient stand-in that answers `status` after `delay` seconds.

    Every request's headers go into `seen` (a list) when one is given, and
    (method, url, json body) into `sent`.
    """

    class FakeClient:
        def __init__(self, *a, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def aclose(self):
            pass

        async def _answer(self, method, url, kw):
            if seen is not None:
                seen.append(kw.get("headers"))
            if sent is not None:
                sent.append((method, str(url), kw.get("json")))
            if delay:
                await asyncio.sleep(delay)
            return httpx.Response(status, content=body, request=httpx.Request(method, url))

        async def get(self, url, **kw):
            return await self._answer("GET", url, kw)

        async def post(self, url, **kw):
            return await self._answer("POST", url, kw)

        async def request(self, method, url, **kw):
            return await self._answer(method, url, kw)

    return FakeClient


class FakeGraph:
    """A stand-in for app.db.Graph: answers each fixed query from a table, records every call.

    `answers` maps a query constant (e.g. queries.STATUS) to its rows, or to a
    function of the params that returns rows. `down=True` makes every call raise
    DatabaseUnavailable, like a paused Aura instance.
    """

    def __init__(self, answers=None, down=False):
        self.answers = answers or {}
        self.down = down
        self.calls = []  # (kind, query, params)

    async def _run(self, kind, query, params):
        from app.db import DatabaseUnavailable, QueryResult

        self.calls.append((kind, query, params))
        if self.down:
            raise DatabaseUnavailable("paused")
        rows = self.answers.get(query, [])
        rows = rows(params) if callable(rows) else rows
        return QueryResult(rows=[dict(r) for r in rows], ms=5, server_ms=2)

    async def read(self, query, **params):
        return await self._run("read", query, params)

    async def write(self, query, **params):
        return await self._run("write", query, params)

    async def ping(self):
        from app.db import DatabaseUnavailable

        if self.down:
            raise DatabaseUnavailable("paused")

    def writes(self):
        return [c for c in self.calls if c[0] == "write"]
