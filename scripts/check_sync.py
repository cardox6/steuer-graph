"""Check that a recorded call's events line up with its audio.

    uv run python scripts/check_sync.py <call_id>

Every time Lena starts speaking (an `agent_state` `speaking` event) her voice
should start in the recording a moment later. This finds voice onsets in the
agent channel of audio.ogg and reports how far each one is from its event.
Exits 0 when the median is at most 100 ms.
"""

import argparse
import json
import os
import statistics
import sys
from pathlib import Path

import numpy as np

AGENT_CHANNEL = 1  # LiveKit RecorderIO: channel 0 = input (caller), 1 = output (agent)
FRAME_S = 0.01
LEAD_S = 0.25  # an onset may come slightly before its event and still be its own
MAX_MEDIAN_MS = 100


def onsets(samples: np.ndarray, rate: int, threshold_db: float = -35.0, min_gap_s: float = 0.3) -> list[float]:
    """Seconds where sound starts after at least `min_gap_s` of quiet (10 ms frames, RMS in dBFS)."""
    hop = max(1, int(rate * FRAME_S))
    n = len(samples) // hop
    if n == 0:
        return []
    frames = samples[: n * hop].astype(np.float64).reshape(n, hop)
    db = 20 * np.log10(np.sqrt(np.mean(frames**2, axis=1)) + 1e-12)
    out: list[float] = []
    last_loud = None
    for i in np.flatnonzero(db > threshold_db):
        t = i * hop / rate
        if last_loud is None or t - last_loud > min_gap_s:
            out.append(t)
        last_loud = t
    return out


def offsets(states: list[float], found: list[float]) -> list[float]:
    """Seconds from each speaking state to the first onset at or after it (allowing LEAD_S early)."""
    out = []
    for s in states:
        later = [o for o in found if o >= s - LEAD_S]
        if later:
            out.append(min(later) - s)
    return out


def _agent_channel(path: Path) -> tuple[np.ndarray, int]:
    import av

    with av.open(str(path)) as container:
        stream = container.streams.audio[0]
        chunks = [frame.to_ndarray() for frame in container.decode(stream)]
        rate = stream.rate
    data = np.concatenate(chunks, axis=1)  # planar float: (channels, samples)
    return data[min(AGENT_CHANNEL, data.shape[0] - 1)], rate


def main(argv: list[str] | None = None, root: Path | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("call")
    args = p.parse_args(argv)
    from app.feed import valid_call_id

    if not valid_call_id(args.call):
        print(f"bad call id: {args.call!r}")
        return 1
    d = (root or Path(os.environ.get("RECORDINGS_DIR", "recordings"))) / args.call
    for name in ("call.json", "audio.json", "audio.ogg", "events.jsonl"):
        if not (d / name).exists():
            print(f"Missing {name} in {d}")
            return 1

    call_ts = json.loads((d / "call.json").read_text(encoding="utf-8"))["started_ts"]
    audio_ts = json.loads((d / "audio.json").read_text(encoding="utf-8"))["started_ts"]
    offset_s = audio_ts - call_ts  # call clock = audio time + offset_s
    events = [json.loads(line) for line in (d / "events.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    states = [e["t"] - offset_s for e in events if e.get("type") == "agent_state" and e.get("state") == "speaking"]

    samples, rate = _agent_channel(d / "audio.ogg")
    diffs = offsets(states, onsets(samples, rate))
    if not diffs:
        print("No speaking states matched an onset.")
        return 1
    ms = [abs(x) * 1000 for x in diffs]
    median = statistics.median(ms)
    print(f"{len(ms)} of {len(states)} speaking states matched; median {median:.0f} ms, max {max(ms):.0f} ms")
    return 0 if median <= MAX_MEDIAN_MS else 1


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    sys.exit(main())
