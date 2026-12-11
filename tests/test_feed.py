"""The per-call event log: one clock per call, safe folder names, slow tabs don't block."""

import json

import pytest

from app.feed import Feed

SNAP = {"nodes": [], "rels": []}


def test_events_get_the_call_clock_and_a_sequence(tmp_path):
    f = Feed(tmp_path)
    f.start_call("c1", ts=1000.0, snapshot=SNAP)
    e = f.add({"call": "c1", "type": "user_said", "ts": 1002.5, "src": "agent", "text": "Hallo"})
    assert (e["seq"], e["t"]) == (1, 2.5)
    last = json.loads((tmp_path / "c1" / "events.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert last["text"] == "Hallo"


@pytest.mark.parametrize("bad", ["../x", "a/b", "", "x" * 81, "c:1"])
def test_bad_call_ids_are_refused(tmp_path, bad):
    with pytest.raises(ValueError):
        Feed(tmp_path).start_call(bad, ts=0, snapshot=SNAP)
    assert list(tmp_path.iterdir()) == []


def test_unknown_call_is_dropped(tmp_path):
    assert Feed(tmp_path).add({"call": "nope", "type": "x", "ts": 1, "src": "agent"}) is None


def test_bad_call_id_in_an_event_is_dropped(tmp_path):
    assert Feed(tmp_path).add({"call": "../etc", "type": "x", "ts": 1, "src": "agent"}) is None


def test_call_resumes_after_api_restart(tmp_path):
    Feed(tmp_path).start_call("c1", ts=1000.0, snapshot=SNAP)
    assert Feed(tmp_path).add({"call": "c1", "type": "x", "ts": 1001.0, "src": "agent"})["seq"] == 1


def test_stalled_subscriber_does_not_block_the_others(tmp_path):
    f = Feed(tmp_path)
    slow = f.subscribe(maxsize=1)
    fast = f.subscribe()
    f.start_call("c1", ts=0, snapshot=SNAP)
    for i in range(5):
        f.add({"call": "c1", "type": "x", "ts": i, "src": "agent"})
    assert (slow.qsize(), fast.qsize(), len(f.events("c1"))) == (1, 6, 6)


def test_calls_list_a_call_without_audio_or_end(tmp_path):
    f = Feed(tmp_path)
    f.start_call("c1", ts=0, snapshot=SNAP)
    assert f.calls()[0] == {"call": "c1", "started_ts": 0, "events": 1, "has_audio": False, "has_subtitles": False}


@pytest.mark.parametrize("device", ["NUL", "nul", "CON", "Aux", "PRN", "COM1", "lpt9", "COM0"])
def test_windows_device_names_are_no_call_ids(tmp_path, device):
    """On Windows, a folder named NUL or COM1 is a device, not a folder: refuse it like any bad id."""
    from app.feed import valid_call_id

    assert not valid_call_id(device)
    with pytest.raises(ValueError):
        Feed(tmp_path).start_call(device, ts=0, snapshot=SNAP)


def test_names_that_only_start_like_a_device_are_fine():
    from app.feed import valid_call_id

    assert all(valid_call_id(c) for c in ["NULL", "console", "COM10", "auxiliary", "c1"])


def test_a_repeated_call_started_keeps_the_first_start(tmp_path):
    f = Feed(tmp_path)
    f.start_call("c1", ts=1000.0, snapshot=SNAP)
    f.add({"call": "c1", "type": "user_said", "ts": 1002.0, "src": "agent", "text": "Hallo"})
    assert f.start_call("c1", ts=1005.0, snapshot={"nodes": ["changed"], "rels": []}) is None
    e = f.add({"call": "c1", "type": "x", "ts": 1006.0, "src": "agent"})
    assert (e["seq"], e["t"]) == (2, 6.0)
    assert [x["type"] for x in f.events("c1")] == ["call_started", "user_said", "x"]
    assert json.loads((tmp_path / "c1" / "graph.json").read_text(encoding="utf-8")) == SNAP


def test_a_repeated_call_started_after_a_restart_keeps_the_first_start(tmp_path):
    Feed(tmp_path).start_call("c1", ts=1000.0, snapshot=SNAP)
    f = Feed(tmp_path)
    assert f.start_call("c1", ts=1005.0) is None
    assert f.add({"call": "c1", "type": "x", "ts": 1001.0, "src": "agent"})["t"] == 1.0
