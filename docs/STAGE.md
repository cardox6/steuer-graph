# The talk stage: recording the demo

The talk demo is a recorded video of two real calls. Jonas Weber calls Lena, the agent. Next to the call, a graph view shows each query and write as it happens. The view is driven only by events the agent and the API logged during the call: nothing on screen is staged by hand. Camera direction moves the camera and nothing else.

Everything for one call lives in `recordings/<call_id>/`, which git ignores:

| File | Written by |
|---|---|
| `call.json`, `graph.json`, `events.jsonl` | the API's event feed, during the call |
| `audio.ogg`, `audio.json` | the agent, when the call ends (stereo: channel 0 Jonas, channel 1 Lena) |
| `subtitles.json` | `scripts/subtitles.py` |
| `positions.json` | the stage, when you press P |

## Run it

Use three PowerShell terminals, all started from the repo root:

```powershell
uv run uvicorn app.main:app --port 8000
```

```powershell
$env:REALTIME_PROVIDER = "azure"; uv run python voice/agent.py dev
```

```powershell
cd stage; npm install; npm run dev    # stage on http://localhost:5173
```

The agent, the API and the stage must all use the same API. If another process already holds :8000, start the API with `--port 8010`. Then set `$env:STEUER_GRAPH_API = "http://127.0.0.1:8010"` in the agent's terminal and `$env:STAGE_API = "http://127.0.0.1:8010"` in the stage's terminal. Start the agent and the API from the same repo root so they share `recordings/`. Otherwise set `RECORDINGS_DIR` to the same absolute path in both.

`http://localhost:5173` is the live view for rehearsals. It shows events as they arrive and adds a small grey raw transcript. Open it before the call starts and wait for the HUD to read `live`: a view that connects mid-call misses the events that came before it. A replay always has every event. `http://localhost:5173/?call=<call_id>` replays a recorded call.

## The two calls

1. **Before call 1 only**, run `uv run python scripts/reset_demo.py`. It deletes earlier demo calls from the graph and marks the bathroom invoice (B004) as missing again.
2. Record call 1 through the LiveKit Agents Playground. Read Jonas's lines from `story/jonas_lines.json` (`call1`). Afterwards, find the call id at the top of `http://127.0.0.1:8000/calls` (newest first) or in `recordings/`.
3. Run `uv run python scripts/beats.py <call1> --part call1`. Every beat must show ✓. A ✗ means retake the call: first drop the failed take's summary with `uv run python scripts/drop_take.py <failed call>`, then record again.
4. Run `uv run python scripts/post_arrives.py`. The invoice arrives at the firm between the calls.
5. Record call 2 **at least one day later**, so "last time" is a real day ago, with the `call2` lines. Then run `uv run python scripts/beats.py <call2> --part call2 --after <call1>`. It passes only if Lena read back call 1's own summary. To retake call 2, first run `uv run python scripts/drop_take.py <failed call2>`; otherwise the next take reads the failed take's summary as "last time". **Never run `reset_demo` between the two calls**: it would delete call 1's summary too.

## Turn the calls into video

6. Build the subtitles: `uv run python scripts/subtitles.py <call> --part call1|call2` for each call. This needs `AZURE_TRANSLATOR_KEY` and `AZURE_TRANSLATOR_REGION` in `.env`, from a free-tier Azure AI Translator resource. Each `unscripted: "…"` line is something Jonas said that is not in the script. That line gets no subtitle, so retake the call if it matters. Each `untimed: "…"` line had no speaking state in the log, so its subtitle shows for an estimated span before its transcript. Check that span in the replay.
7. Create `stage/direction/<call2>.json` containing at least `{"carry_status_from": "<call1>"}`. Call 2 then starts from the statuses call 1 left behind: B004 stays red until Lena reads it as arrived. `start_at` is optional.

   The camera follows default rules: each query closes in on its origin node, then frames every node it lit; each write closes in on the new node and its neighbours; the call ends on a wide shot. A direction file overrides single events. List the shots for an event under `shots`:

   ```json
   { "shots": [ { "seq": 47, "list": [
     { "shot": "close", "keys": ["Paragraph:9"], "at": 0, "ms": 1300 },
     { "shot": "wide", "at": 1800, "ms": 4000 }
   ] } ] }
   ```

   `shot` is `wide`, `close` (names its node in `keys`) or `fit` (frames all `keys`). Every shot needs `at` (the delay after the event, in ms) and `ms` (the move's length, in ms). `close` and `fit` name their nodes in `keys`; `wide` takes none. `span` is optional. The old `camera` cues (`{"seq": 12, "fit": ["Mandant:M002", "Beleg:B004"], "ms": 1200}`) still work. The stage refuses a direction file that names a node or seq the call lacks, and the banner says why. Call 1's file, `stage/direction/20261211-124822-console-cab5db96.json`, is a worked example.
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
