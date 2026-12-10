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


def fake_client(status=200, delay=0.0, seen=None, body=b"{}"):
    """An httpx.AsyncClient stand-in that answers `status` after `delay` seconds.

    Every request's headers go into `seen` (a list) when one is given.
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
