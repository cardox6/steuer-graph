"""The per-call event log the stage is made from.

One process owns the clock and the log: every event carries the sender's own
epoch timestamp `ts`; the feed adds `seq` and `t` (seconds since the call's
`call_started`), appends it to recordings/<call>/events.jsonl and hands it to
every WebSocket subscriber. A subscriber that can't keep up loses events; the
log and the other subscribers never wait for it.
"""

import asyncio
import json
import logging
import re
from pathlib import Path

log = logging.getLogger("steuer-graph.feed")

CALL_ID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
# On Windows these names are devices, not folders, whatever the case.
WINDOWS_DEVICE = re.compile(r"^(CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])$", re.IGNORECASE)


def valid_call_id(call: object) -> bool:
    """A call id is also a folder name under recordings/, so it must be a safe one on every OS."""
    return isinstance(call, str) and CALL_ID.fullmatch(call) is not None and not WINDOWS_DEVICE.fullmatch(call)


class Feed:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self._calls: dict[str, dict] = {}  # call -> {"started_ts": float, "seq": int}
        self._subscribers: set[asyncio.Queue] = set()

    # --- calls -------------------------------------------------------------

    def _dir(self, call: str) -> Path:
        if not valid_call_id(call):
            raise ValueError(f"bad call id: {call!r}")
        return self.root / call

    def start_call(self, call: str, ts: float, snapshot: dict | None = None, provider: str = "") -> dict | None:
        """Register a call and log call_started; None if the call already started.

        The snapshot may follow later via save_graph, so events that arrive while
        it is being read are not refused. A second call_started for the same call
        changes nothing: its clock, sequence and starting graph stay the first ones.
        """
        d = self._dir(call)
        if self._known(call) is not None:
            log.warning("repeated call_started ignored: %r", call)
            return None
        d.mkdir(parents=True, exist_ok=True)
        (d / "call.json").write_text(json.dumps({"call": call, "started_ts": ts, "provider": provider}), encoding="utf-8")
        if snapshot is not None:
            self.save_graph(call, snapshot)
        self._calls[call] = {"started_ts": ts, "seq": -1}
        return self._append(call, {"call": call, "type": "call_started", "ts": ts, "src": "agent", "provider": provider})

    def save_graph(self, call: str, snapshot: dict) -> None:
        """The graph the stage starts this call from."""
        (self._dir(call) / "graph.json").write_text(json.dumps(snapshot, ensure_ascii=False), encoding="utf-8")

    def _known(self, call: object) -> dict | None:
        if not valid_call_id(call):
            return None
        state = self._calls.get(call)
        if state is None:
            # API restarted mid-call: pick the call up again from disk.
            meta = self.root / call / "call.json"
            if not meta.exists():
                return None
            seq = len(self._read(call)) - 1
            state = self._calls[call] = {"started_ts": json.loads(meta.read_text(encoding="utf-8"))["started_ts"], "seq": seq}
        return state

    def add(self, event: dict) -> dict | None:
        """Stamp, log and broadcast one event; None if its call is unknown."""
        call = event.get("call")
        if self._known(call) is None:
            log.warning("event for unknown call dropped: %r", call)
            return None
        return self._append(call, dict(event))

    def _append(self, call: str, event: dict) -> dict:
        state = self._calls[call]
        state["seq"] += 1
        event["seq"] = state["seq"]
        event["t"] = round(float(event.get("ts", state["started_ts"])) - state["started_ts"], 3)
        with (self.root / call / "events.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")
        for q in list(self._subscribers):
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:
                pass  # this tab is behind; it misses the event, nobody else waits
        return event

    # --- reading -----------------------------------------------------------

    def _read(self, call: str) -> list[dict]:
        path = self._dir(call) / "events.jsonl"
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def events(self, call: str) -> list[dict]:
        return sorted(self._read(call), key=lambda e: (e.get("t", 0), e.get("seq", 0)))

    def calls(self) -> list[dict]:
        out = []
        if not self.root.exists():
            return out
        for d in self.root.iterdir():
            meta = d / "call.json"
            if not (d.is_dir() and valid_call_id(d.name) and meta.exists()):
                continue
            out.append({
                "call": d.name,
                "started_ts": json.loads(meta.read_text(encoding="utf-8"))["started_ts"],
                "events": len(self._read(d.name)),
                "has_audio": (d / "audio.ogg").exists(),
                "has_subtitles": (d / "subtitles.json").exists(),
            })
        return sorted(out, key=lambda c: c["started_ts"], reverse=True)

    def path(self, call: str, name: str) -> Path:
        """A file inside a call's folder (the call id is validated)."""
        return self._dir(call) / name

    # --- subscribers -------------------------------------------------------

    def subscribe(self, maxsize: int = 1000) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=maxsize)
        self._subscribers.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self._subscribers.discard(q)
