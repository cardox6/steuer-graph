# The talk stage: recording the demo

The talk demo is a recorded video of two real calls. Jonas Brückner calls Lena, the agent. Next to the call, a graph view shows each query and write as it happens. The view is driven only by events the agent and the API logged during the call: nothing on screen is staged by hand. Camera direction moves the camera and nothing else.

Everything for one call lives in `recordings/<call_id>/`, which git ignores:

| File | Written by |
|---|---|
| `call.json`, `graph.json`, `events.jsonl` | the API's event feed, during the call |
| `audio.ogg`, `audio.json` | the agent, when the call ends (stereo: channel 0 Jonas, channel 1 Lena) |
| `subtitles.json` | `scripts/subtitles.py` |
| `positions.json` | the stage, when you press P |

## Run it

Use three terminals, all started from the repo root:

```bash
uv run uvicorn app.main:app                          # API on :8000
REALTIME_PROVIDER=azure uv run python voice/agent.py dev
npm --prefix stage install && npm --prefix stage run dev   # stage on http://localhost:5173
```

If another API already holds :8000, start this one with `--port 8010` and point the stage at it with `STAGE_API=http://127.0.0.1:8010`. On Windows, set `$env:STAGE_API` before `npm run dev`.

`http://localhost:5173` is the live view for rehearsals. It shows events as they arrive and adds a small grey raw transcript. Open it before the call starts and wait for the HUD to read `live`: a view that connects mid-call misses the events that came before it. A replay always has every event. `http://localhost:5173/?call=<call_id>` replays a recorded call.

## The two calls

1. **Before call 1 only**, run `uv run python scripts/reset_demo.py`. It deletes earlier demo calls from the graph and marks the bathroom invoice (B004) as missing again.
2. Record call 1 through the LiveKit Agents Playground. Read Jonas's lines from `story/jonas_lines.json` (`call1`). Afterwards, find the call id at the top of `http://127.0.0.1:8000/calls` (newest first) or in `recordings/`.
3. Run `uv run python scripts/beats.py <call1> --part call1`. Every beat must show ✓. A ✗ means retake the call.
4. Run `uv run python scripts/post_arrives.py`. The invoice arrives at the firm between the calls.
5. Record call 2 **at least one day later**, so "last time" is a real day ago, with the `call2` lines. Then run `uv run python scripts/beats.py <call2> --part call2`. **Never run `reset_demo` between the two calls**: call 2 has to remember call 1.

## Turn the calls into video

6. Build the subtitles: `uv run python scripts/subtitles.py <call> --part call1|call2` for each call. This needs `AZURE_TRANSLATOR_KEY` and `AZURE_TRANSLATOR_REGION` in `.env`, from a free-tier Azure AI Translator resource. Each `unscripted: "…"` line is something Jonas said that is not in the script. That line gets no subtitle, so retake the call if it matters.
7. Create `stage/direction/<call2>.json` containing at least `{"carry_status_from": "<call1>"}`. Call 2 then starts from the statuses call 1 left behind: B004 stays red until Lena reads it as arrived. Camera cues (`{"seq": 12, "fit": ["Mandant:M002", "Beleg:B004"], "ms": 1200}`) and `start_at` are optional.
8. Run `uv run python scripts/check_sync.py <call>`. The median must be ≤ 100 ms.
9. Open `?call=<call>`. When the layout looks good, press **P**, then reload to check it comes back.
10. Screen-record the replay at 1920×1080 with the stage window in view, for example with an OBS window capture and the tab's audio. A hidden or minimised window stops the browser's animation frames, so the camera and effects freeze.
11. Make a short live cut of the Aura console showing the receipt query from [DEMO.md](DEMO.md).

## Replay keys

| Key | Action |
|---|---|
| Space | play / pause |
| R | restart (from `start_at` if direction sets one) |
| ← / → | 5 s back / forward |
| P | save the current node positions for this call |
| H | hide the HUD |
