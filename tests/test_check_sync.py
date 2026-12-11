"""Onset detection for the audio/event sync check."""

import numpy as np
import pytest

from scripts.check_sync import main, offsets, onsets


def test_onsets_find_tones_after_silence():
    rate = 16000
    x = np.zeros(rate * 3, dtype=np.float32)
    for s in (1.0, 2.5):
        i = int(s * rate)
        x[i:i + 4000] = 0.3 * np.sin(np.arange(4000) / 4)
    assert [round(o, 2) for o in onsets(x, rate)] == [1.0, 2.5]


def test_silence_has_no_onsets():
    assert onsets(np.zeros(16000, dtype=np.float32), 16000) == []


def test_each_speaking_state_pairs_with_the_next_onset():
    # states at audio time 0.95 and 2.4; voice starts at 1.0 and 2.5
    assert [round(d, 3) for d in offsets([0.95, 2.4], [1.0, 2.5])] == [0.05, 0.1]


def test_a_state_with_no_onset_after_it_is_skipped():
    assert offsets([3.0], [1.0]) == []


def _write_ogg(path, left, right, rate=48000):
    import av

    with av.open(str(path), "w", format="ogg") as out:
        stream = out.add_stream("opus", rate=rate, layout="stereo")
        hop = 960
        stereo = np.stack([left, right]).astype(np.float32)
        for i in range(0, stereo.shape[1] - hop + 1, hop):
            frame = av.AudioFrame.from_ndarray(np.ascontiguousarray(stereo[:, i:i + hop]), format="fltp", layout="stereo")
            frame.sample_rate = rate
            for packet in stream.encode(frame):
                out.mux(packet)
        for packet in stream.encode(None):
            out.mux(packet)


def test_check_sync_reads_the_agent_channel_of_a_real_recording(tmp_path, capsys):
    import json

    from scripts.check_sync import main

    rate = 48000
    caller = np.zeros(rate * 3, dtype=np.float32)
    agent = np.zeros(rate * 3, dtype=np.float32)
    caller[int(0.3 * rate):int(0.6 * rate)] = 0.3 * np.sin(np.arange(int(0.3 * rate)) / 4)  # Jonas, must be ignored
    agent[int(1.0 * rate):int(1.5 * rate)] = 0.3 * np.sin(np.arange(int(0.5 * rate)) / 4)
    d = tmp_path / "c1"
    d.mkdir()
    _write_ogg(d / "audio.ogg", caller, agent, rate)
    (d / "call.json").write_text(json.dumps({"call": "c1", "started_ts": 100.0}), encoding="utf-8")
    (d / "audio.json").write_text(json.dumps({"started_ts": 100.5}), encoding="utf-8")
    # Lena starts speaking at call time 1.5 = audio time 1.0
    (d / "events.jsonl").write_text(json.dumps({"type": "agent_state", "t": 1.5, "state": "speaking"}) + "\n", encoding="utf-8")
    assert main(["c1"], root=tmp_path) == 0
    assert "1 of 1 speaking states matched" in capsys.readouterr().out


@pytest.mark.parametrize("bad", ["../c1", "a/b", "NUL"])
def test_check_sync_refuses_a_bad_call_id(tmp_path, capsys, bad):
    (tmp_path / "x").mkdir()
    assert main([bad], root=tmp_path / "x") == 1
    assert "bad call id" in capsys.readouterr().out
