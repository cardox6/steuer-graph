# Talk stage, part 1: live graph view, event feed and replay — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn a real SteuerGraph call into an epic, honest demo video: every tool read, query and written node is logged as a timestamped event with the call audio, and a dark NVL stage replays it in sync with German/English subtitles.

**Architecture:** The agent reports session and tool events fire-and-forget to the API; the API adds its own query timings and the node keys each answer was built from, writes one JSONL log per call under `recordings/`, and broadcasts every event over a WebSocket. The agent saves LiveKit's stereo call recording next to the log at session end. `stage/` (Vite + TypeScript + NVL) turns events into effects through a pure director, live from the WebSocket for rehearsals or replayed against the audio for the recording.

**Tech Stack:** Python 3.12, FastAPI, neo4j async driver, LiveKit Agents 1.7 (`AgentServer`, `RecorderIO` via `record=`), httpx, Azure AI Translator REST v3, PyAV + numpy (already installed with LiveKit); Node 22, Vite, TypeScript, Vitest, `@neo4j-nvl/base`.

**Spec:** `docs/superpowers/specs/2026-12-07-talk-stage-live-view-design.md`

## Global Constraints

- Dates: talk Tue 15 Dec 2026; recording by Thu 10 Dec; the view works end to end by **Wed 9 Dec**.
- Must work by Wed 9 Dec: event log, replay with audio, graph animations from tool reads, the new call node, subtitles. If time runs short, cut the hop strip's numbers first (Task 10), then "words light nodes" (Task 9).
- **Nothing on screen that didn't happen in the call.** Replay re-renders real events and never adds new ones. Timings are only real measurements; a hop that can't be measured gets no number.
- **The feed never slows down or breaks a call.** Reporting is fire-and-forget. Failures of the feed, view or translator are logged and never raised into the voice path.
- No credentials in the browser. The stage gets everything from the API, never from Aura directly.
- Output is 1920×1080. Text must be readable from the back of a room (minimum sizes are in Task 5 and Task 6).
- Public repo: no secrets and no private project names. Never mention the user's previous employer in code, docs, commits or on screen.
- Stack stays as is: LiveKit Agents 1.7 with Azure OpenAI Realtime `gpt-realtime-mini` (`REALTIME_PROVIDER=azure`), FastAPI, AuraDB instance `297229d7`, Windows dev machine. The voice pipeline does not change.
- Every query stays fixed and parameterized in `app/queries.py`. No text2cypher.
- The Translator key lives only in `.env` (`AZURE_TRANSLATOR_KEY`, `AZURE_TRANSLATOR_REGION`) and is never committed. The translator feeds only subtitles.
- Per-call logs, audio, snapshots and subtitles live in git-ignored `recordings/<call_id>/`.
- Shared names used in Python and TypeScript:
  - node key `"<Label>:<id>"`, e.g. `Beleg:B004`, `Paragraph:35a`, `Interaction:<uuid>`
  - relationship triple `[fromKey, TYPE, toKey]`
  - relationship id `"<fromKey>|<TYPE>|<toKey>"`
  - call id must match `^[A-Za-z0-9_-]{1,80}$`
- Palette, taken from the agreed sketch:

  | Element | Colour |
  |---|---|
  | Mandant | `#4f8cff` |
  | Fall | `#a46bff` |
  | Beleg vorhanden | `#3ecf8e` |
  | Beleg fehlt | `#ff5d5d` |
  | Frist | `#8fa3bf` |
  | Paragraph | `#ffb547` |
  | Interaction | `#ff6bcb` |
  | Lena | azure `#0078d4` → `#2fd4e6` |
  | Background | `#0b0f1a` / `#0e1320` |

## Review Focus

1. **A call id from the network becomes a folder name.** An id outside `^[A-Za-z0-9_-]{1,80}$` (e.g. `../x`, `a/b`, empty, 81 characters) is refused with 400 and nothing is written outside `recordings/` (Task 3).
2. **The API stops or hangs mid-call.** `Reporter.emit` returns at once, and every tool still answers within the 8-second ceiling (Task 2, Task 4).
3. **A browser tab stalls on the WebSocket.** The log and other tabs keep receiving events; only the stalled tab drops them (Task 3).
4. **A call ends abnormally** (agent crash, no `audio.ogg`, no `call_ended`). The call is still listed, and replay runs on a plain clock with a visible "no audio" banner (Task 3, Task 7).
5. **Jonas says something that isn't in his script** ("Ähm ja", a cough transcribed as a word). No subtitle is shown, and the subtitle script prints the unmatched utterance (Task 6).

---

## File structure

| File | Responsibility |
|---|---|
| `seed/seed.cypher` | December timeline (Fristen, Jonas's past calls) |
| `scripts/post_arrives.py` | "The office opens the post": B004 → vorhanden |
| `scripts/reset_demo.py` | Also undoes `post_arrives` |
| `voice/agent.py` | One API choke point with the 8 s ceiling and `X-Call-Id`; `AgentServer` with `on_session_end`; recording on; prompt rules for the beats |
| `voice/feed.py` | `Reporter` (fire-and-forget events), session-event mapping, call ids, saving the recording |
| `app/graphkeys.py` | Pure: node keys, relationship triples and Beleg states from query rows; stripping `_private` fields |
| `app/feed.py` | Pure-ish `Feed`: call clock, seq, JSONL log, snapshot file, subscriber queues |
| `app/queries.py` | `_id` fields on existing queries; new `SNAPSHOT` |
| `app/main.py` | Traced queries, `/events`, `/ws`, `/graph`, `/calls/...` |
| `scripts/subtitles.py` | Timeline from events, Jonas lines matched to the script, Lena lines translated → `subtitles.json` |
| `scripts/check_sync.py` | Measures audio onset against `agent_state speaking` |
| `scripts/beats.py` | Reports which story beats fired in a call's log |
| `story/jonas_lines.json` | Jonas's scripted lines, German and English, for both calls |
| `stage/` | Vite + TS + NVL stage. `director.ts` (pure events → effects), `motion.ts` (overlay animations), `graph.ts` (NVL), `sources.ts` (live WS), `replay.ts`, `direction.ts`, `subtitles.ts`, `words.ts`, `hops.ts`, `main.ts` |
| `stage/direction/<call_id>.json` | Camera direction per beat for one recorded call |
| `docs/STAGE.md` | Runbook: rehearse, record, subtitle, replay, screen-record |

Order of work: Tasks 1, 2 and 3 are independent of each other. Task 4 needs Tasks 2 and 3. Task 5 needs Task 3. Tasks 6 and 7 need Tasks 4 and 5. Task 8 needs Tasks 1 and 4. Tasks 9 and 10 need Task 5.

---

### Task 1: December timeline and "the post arrives"

**Files:**
- Modify: `seed/seed.cypher` (Fristen and Interactions blocks)
- Create: `scripts/post_arrives.py`
- Modify: `scripts/reset_demo.py`
- Modify: `docs/DEMO.md` (the "Frist 30.09." row)
- Test: `tests/test_story_data.py` (runs against the Aura instance in `.env`, like `tests/test_interaction.py`)

**Interfaces:**
- Produces: `post_arrives.main() -> None`, `reset_demo.reset_post() -> None`, `reset_demo.delete_agent_interactions() -> int`. `reset_demo.main()` calls both.

**Values. Checked 7 Dec 2026; don't re-derive.** With an adviser, the 2025 return is due at the end of February 2027 (§ 149 Abs. 3 AO). 28 Feb 2027 is a Sunday, so the deadline moves to **1 March 2027** (§ 108 Abs. 3 AO).

- FR01 (F002) and FR02 (F005): `art: 'Abgabefrist ESt 2025'`, `datum: date('2027-03-01')`.
- New FR06 on F002: `art: 'Belege an Kanzlei'`, `datum: date('2027-01-15')`.
  - This is the builder's call: an office-internal hand-in date, so the call has near-term pressure while the legal date stays real.
- I001 → `datetime('2026-11-16T10:12:00')`; I003 → `datetime('2026-11-27T09:05:00')`. The texts stay the same.
- I002 → `datetime('2026-11-20T14:35:00')`, `zusammenfassung: 'Krankenkassennachweis fehlt noch; Abgabefrist 01.03.2027 genannt.'`
- `post_arrives`:
  ```cypher
  MATCH (b:Beleg {id:'B004'}) SET b.status = 'vorhanden', b.eingegangen = date()
  ```
  B005 stays `fehlt`.
- `reset_post`:
  ```cypher
  MATCH (b:Beleg {id:'B004'}) SET b.status = 'fehlt' REMOVE b.eingegangen
  ```

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_story_data.py — module-scoped TestClient fixture as in test_name_matching.py
from scripts import post_arrives, reset_demo

def _belege(client):
    return {b["art"]: b["status"] for b in client.get("/status/M002").json()["faelle"][0]["belege"]}

def test_status_shows_real_december_deadlines(client):
    fristen = {f["art"]: f["datum"] for f in client.get("/status/M002").json()["faelle"][0]["fristen"]}
    assert fristen == {"Abgabefrist ESt 2025": "2027-03-01", "Belege an Kanzlei": "2027-01-15"}

def test_jonas_seeded_calls_are_in_recent_weeks(client):
    dates = [a["datum"][:10] for a in client.get("/status/M002").json()["letzte_anrufe"]]
    assert [d for d in dates if d < "2026-12-01"] == ["2026-11-27", "2026-11-16"]

def test_post_arrives_flips_only_the_invoice_and_reset_undoes_it(client):
    post_arrives.main()
    try:
        assert _belege(client) == {"Lohnsteuerbescheinigung": "vorhanden",
                                   "Handwerkerrechnung": "vorhanden", "Nachweis Fahrtkosten": "fehlt"}
    finally:
        reset_demo.reset_post()
    assert _belege(client)["Handwerkerrechnung"] == "fehlt"
```

Add an empty `scripts/__init__.py` so `from scripts import ...` works. Never call `reset_demo.main()` from tests: it deletes rehearsal calls.

- [ ] **Step 2: Run them and see them fail**

Run: `uv run pytest tests/test_story_data.py -v`
Expected: FAIL. The deadline is `2026-09-30`, `post_arrives` doesn't exist, and `reset_post` doesn't exist.

- [ ] **Step 3: Implement**

1. Edit `seed.cypher` with the values above.
2. Write `post_arrives.py` (driver setup as in `reset_demo.py`; print `Handwerkerrechnung (B004) eingegangen.`).
3. Split `reset_demo.py` into `reset_post()` and `delete_agent_interactions()`.
4. In `docs/DEMO.md`, change "Frist 30.09." to "Frist 1. März 2027, Belege bis 15. Januar".

- [ ] **Step 4: Re-seed Aura**

Run: `uv run python seed/run_seed.py`
Expected: label counts print, with `Frist: 6`.

- [ ] **Step 5: Run the tests again**

Run: `uv run pytest tests/test_story_data.py -v`
Expected: 3 passed.

Then run: `uv run pytest`
Expected: all pass.

- [ ] **Step 6: Commit**

```bash
git add seed/seed.cypher scripts/__init__.py scripts/post_arrives.py scripts/reset_demo.py docs/DEMO.md tests/test_story_data.py
git commit -m "feat(story): December timeline and the post-arrives step between calls"
```

---

### Task 2: One API client for the tools, with an 8-second ceiling

**Files:**
- Modify: `voice/agent.py` (`_get`, the four read tools, `anruf_protokollieren`, `AgentSession(userdata=...)`)
- Create: `tests/fakes.py` (shared `FakeContext`, `FakeSpeech`, `FakeJob`, `fake_client(...)`)
- Modify: `tests/test_call_end.py` (use `tests/fakes.py`)
- Test: `tests/test_tool_ceiling.py`

**Interfaces:**
- Produces:
  - `TOOL_TIMEOUT_S: float = 8.0`
  - `ZEITLIMIT: str`, exact copy:
    `"[STEUERUNG – NICHT VORLESEN] Die Abfrage dauert gerade zu lange. Entschuldige dich kurz, sag, dass das System gerade langsam ist, und biete einen Rückruf durch eine Kollegin an."`
  - `@dataclass class CallState: call_id: str | None = None` (Task 4 adds `reporter`).
  - `async def _api(context, tool: str, args: dict, method: str, path: str, json: dict | None = None) -> httpx.Response`:
    - the whole request runs under `asyncio.wait_for(..., TOOL_TIMEOUT_S)`
    - sends header `X-Call-Id: <context.userdata.call_id>` when it is set
    - raises `TimeoutError` or `httpx.HTTPError`
    - this is the single choke point Task 4 adds tool events to
  - `async def _get(context, tool: str, args: dict, path: str) -> str`: a 404 gives `FEHLER`, a timeout gives `ZEITLIMIT`, and any other `HTTPError` gives `FEHLER`.
  - `anruf_protokollieren`: a timeout takes the existing failure branch ("Speichern fehlgeschlagen ..."), and the code still ends the call.
- `entrypoint` creates `AgentSession(llm=..., userdata=CallState())`.

- [ ] **Step 1: Move the fakes into `tests/fakes.py`, then write the failing tests**

The fakes:
- `FakeContext(call_id=None)` has `.userdata = CallState(call_id)` and `.speech_handle`.
- `fake_client(status=200, delay=0.0, seen=None)` returns a client class whose `get`/`post` accept `**kw`, sleep `delay`, and record `kw.get("headers")` into `seen`.

```python
def test_slow_read_answers_zeitlimit_within_the_ceiling(monkeypatch):
    monkeypatch.setattr(agent, "TOOL_TIMEOUT_S", 0.05)
    monkeypatch.setattr(agent.httpx, "AsyncClient", fake_client(delay=5))
    t0 = time.monotonic()
    assert asyncio.run(agent.status_abfragen(FakeContext(), mandant="M002")) == agent.ZEITLIMIT
    assert time.monotonic() - t0 < 1.0

def test_slow_save_takes_failure_branch_and_still_hangs_up(monkeypatch, job):
    monkeypatch.setattr(agent, "TOOL_TIMEOUT_S", 0.05)
    monkeypatch.setattr(agent.httpx, "AsyncClient", fake_client(status=201, delay=5))
    ctx = FakeContext()
    out = asyncio.run(agent.anruf_protokollieren(ctx, mandant="M002", zusammenfassung="x"))
    assert "fehlgeschlagen" in out and len(ctx.speech_handle.callbacks) == 1

def test_call_id_travels_as_header(monkeypatch):
    seen = []
    monkeypatch.setattr(agent.httpx, "AsyncClient", fake_client(seen=seen))
    asyncio.run(agent.fehlende_belege(FakeContext("c1"), mandant="M002"))
    assert seen == [{"X-Call-Id": "c1"}]

def test_no_header_without_call_id(monkeypatch):
    seen = []
    monkeypatch.setattr(agent.httpx, "AsyncClient", fake_client(seen=seen))
    asyncio.run(agent.fehlende_belege(FakeContext(), mandant="M002"))
    assert seen in ([None], [{}])
```

- [ ] **Step 2: Run them and see them fail**

Run: `uv run pytest tests/test_tool_ceiling.py tests/test_call_end.py -v`
Expected: the new tests FAIL (`TOOL_TIMEOUT_S`/`ZEITLIMIT`/`CallState` missing). `test_call_end` passes after the move to fakes.

- [ ] **Step 3: Implement `_api`, `_get`, `CallState`, `ZEITLIMIT`**

Route every tool through `_api`. `letzte_anrufe_abfragen` keeps its own post-processing.

- [ ] **Step 4: Run the tests again**

Run: `uv run pytest`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add voice/agent.py tests/fakes.py tests/test_call_end.py tests/test_tool_ceiling.py
git commit -m "feat(voice): 8-second ceiling for tools with a spoken fallback, call id header"
```

---

### Task 3: API event feed, graph keys and snapshot

**Files:**
- Create: `app/graphkeys.py`, `app/feed.py`
- Modify: `app/queries.py`, `app/main.py`, `.gitignore` (add `recordings/`)
- Test: `tests/test_graphkeys.py`, `tests/test_feed.py` (pure, `tmp_path`), `tests/test_feed_api.py` (live Aura)

**Interfaces:**

**Event schema.** Every event is one JSON object per line in `recordings/<call>/events.jsonl`, and the same object goes to the WebSocket. Common fields:
- `call`, `type`
- `ts`: epoch seconds, set by the sender at the moment it happened
- `src`: `"agent"` or `"api"`
- added by the Feed: `seq` (int, from 0) and `t` (seconds = `ts` − the call's start `ts`)

Payload by type:

| type | payload |
|---|---|
| `call_started` | `provider` (str, from `describe_provider()`) |
| `call_ended` | — |
| `user_state`, `agent_state` | `state` |
| `user_said`, `agent_said` | `text` |
| `tool_started` | `tool`, `args` |
| `tool_done` | `tool`, `ms`, `outcome` ∈ `ok`/`not_found`/`error`/`timeout` |
| `query` | `endpoint` ∈ `status`/`missing`/`why`; `query` (constant name); `params`; `ms`; `server_ms`; `nodes` [key]; `rels` [[key,TYPE,key]]; `states` {Beleg key: status} |
| `node_written` | `node` {key,label,caption}; `rels`; `ms`; `server_ms` |
| `model_metrics` | `ttft_ms` (int or null); `duration_ms`; `cancelled` |

**`app/graphkeys.py`:**
- `node_key(label: str, id: str) -> str`
- `strip_private(obj) -> obj`: drops keys starting with `_`, at any depth, in dicts and lists.
- `status_graph(rows: list[dict]) -> dict` → `{nodes, rels, states}`. Same shape for `missing_graph(rows)`, `why_graph(rows)` and `interaction_graph(row, mandant_id)`.

**`app/queries.py`.** Add private fields; the visible fields stay unchanged.
- STATUS:
  - Beleg maps get `_id: b.id`.
  - Frist maps get `_id: fr.id`.
  - Each Fall map gets `_paragraphen: collect(DISTINCT p.id)`.
  - `letzte_anrufe` maps get `_id: i.id`.
- MISSING: adds columns `_mandant_id`, `_beleg_ids`, `_frist_ids`.
- WHY: `betroffene_faelle` maps get `_mandant_id: m.id`.
- LOG_INTERACTION: also returns `datum: toString(i.datum)`.
- New `SNAPSHOT`:
  - Nodes: every Mandant, Fall, Beleg, Frist and Interaction, plus every Paragraph some Fall is GOVERNED_BY, plus those paragraphs' 1-hop `VERWEIST_AUF` neighbours. Each node is `{key, label, caption, status}`.
  - Rels: all `HAT_FALL`, `HAT_BELEG`, `HAT_FRIST`, `GOVERNED_BY`, `CALLED`, plus `VERWEIST_AUF` between included paragraphs.
  - Captions:

    | Label | Caption |
    |---|---|
    | Mandant | name |
    | Fall | art |
    | Beleg | art |
    | Frist | art `·` dd.mm.yyyy |
    | Paragraph | `§ <id>` |
    | Interaction | dd.mm.yyyy |

**`app/feed.py`.** `class Feed(root: Path)`:
- `start_call(call: str, ts: float, snapshot: dict, provider: str = "") -> dict`
  - writes `call.json` and `graph.json`
  - logs `call_started` as seq 0
  - raises `ValueError` for a bad call id
- `add(event: dict) -> dict | None`
  - stamps `seq` and `t`, appends to JSONL, puts the event into every subscriber with `put_nowait`
  - a full queue drops the event for that subscriber only
  - returns `None` for an unknown call
  - resumes a call whose folder exists on disk (API restarted mid-call)
- `subscribe(maxsize: int = 1000) -> asyncio.Queue` and `unsubscribe(q)`
- `events(call) -> list[dict]`, sorted by `t`, then `seq`
- `calls() -> list[dict]`: `{call, started_ts, events, has_audio, has_subtitles}`, newest first

**`app/main.py`.** The feed is created in `lifespan` with root `RECORDINGS_DIR`, default `recordings`.
- `POST /events` → 202.
  - `call_started` runs SNAPSHOT and calls `start_call`.
  - A bad id → 400.
  - An unknown call → 404.
- `WS /ws` streams every stamped event.
- `GET /graph` returns SNAPSHOT for the live view.
- `GET /calls`, `GET /calls/{call}/events`, `GET /calls/{call}/graph`.
- `GET /calls/{call}/audio` and `GET /calls/{call}/subtitles` are file responses; missing → 404.
- `async def run_traced(request, endpoint, name, query, graph_fn, **params) -> list[dict]`:
  - `t0 = time.time()`, then execute
  - `ms` = wall time
  - `server_ms` = `summary.result_available_after + summary.result_consumed_after`
  - When `X-Call-Id` names a known call, `feed.add(...)` a `query` (or `node_written`) event with `ts=t0`. Failures there are logged, never raised.
  - Returns `strip_private` rows.

- [ ] **Step 1: Write the failing pure tests**

```python
# tests/test_graphkeys.py
ROW = {"mandant_id": "M002", "name": "Jonas Brückner", "typ": "Privatperson",
       "faelle": [{"fall": "F002", "art": "ESt-Erklärung 2025", "status": "wartet auf Belege",
                   "belege": [{"_id": "B004", "art": "Handwerkerrechnung", "status": "fehlt"}],
                   "fristen": [{"_id": "FR01", "art": "Abgabefrist ESt 2025", "datum": "2027-03-01"}],
                   "paragraphen": ["§ 35a EStG – Handwerker- und haushaltsnahe Leistungen"],
                   "_paragraphen": ["35a"]}],
       "letzte_anrufe": [{"_id": "I003", "datum": "2026-11-27T09:05:00", "zusammenfassung": "…"}]}

def test_status_graph_walks_from_client_to_receipts():
    g = status_graph([ROW])
    for rel in (["Mandant:M002", "HAT_FALL", "Fall:F002"], ["Fall:F002", "HAT_BELEG", "Beleg:B004"],
                ["Fall:F002", "HAT_FRIST", "Frist:FR01"], ["Fall:F002", "GOVERNED_BY", "Paragraph:35a"],
                ["Mandant:M002", "CALLED", "Interaction:I003"]):
        assert rel in g["rels"]
    assert set(g["nodes"]) >= {"Mandant:M002", "Beleg:B004", "Paragraph:35a", "Interaction:I003"}
    assert g["states"] == {"Beleg:B004": "fehlt"}

def test_strip_private_removes_underscore_keys_at_any_depth():
    s = strip_private(ROW)
    assert s["faelle"][0]["belege"][0] == {"art": "Handwerkerrechnung", "status": "fehlt"}
    assert "_paragraphen" not in s["faelle"][0] and "_id" not in s["letzte_anrufe"][0]

def test_why_graph_has_citations_and_governed_cases():
    g = why_graph([{"paragraph": "35a", "verweist_auf": ["35"], "verwiesen_von": ["10"],
                    "betroffene_faelle": [{"fall": "F002", "art": "x", "mandant": "Jonas Brückner", "_mandant_id": "M002"}]}])
    assert ["Paragraph:35a", "VERWEIST_AUF", "Paragraph:35"] in g["rels"]
    assert ["Paragraph:10", "VERWEIST_AUF", "Paragraph:35a"] in g["rels"]
    assert ["Fall:F002", "GOVERNED_BY", "Paragraph:35a"] in g["rels"]
```

```python
# tests/test_feed.py
SNAP = {"nodes": [], "rels": []}

def test_events_get_the_call_clock_and_a_sequence(tmp_path):
    f = Feed(tmp_path); f.start_call("c1", ts=1000.0, snapshot=SNAP)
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

def test_call_resumes_after_api_restart(tmp_path):
    Feed(tmp_path).start_call("c1", ts=1000.0, snapshot=SNAP)
    assert Feed(tmp_path).add({"call": "c1", "type": "x", "ts": 1001.0, "src": "agent"})["seq"] == 1

def test_stalled_subscriber_does_not_block_the_others(tmp_path):
    f = Feed(tmp_path); slow = f.subscribe(maxsize=1); fast = f.subscribe()
    f.start_call("c1", ts=0, snapshot=SNAP)
    for i in range(5):
        f.add({"call": "c1", "type": "x", "ts": i, "src": "agent"})
    assert (slow.qsize(), fast.qsize(), len(f.events("c1"))) == (1, 6, 6)

def test_calls_list_a_call_without_audio_or_end(tmp_path):
    f = Feed(tmp_path); f.start_call("c1", ts=0, snapshot=SNAP)
    assert f.calls()[0] == {"call": "c1", "started_ts": 0, "events": 1, "has_audio": False, "has_subtitles": False}
```

- [ ] **Step 2: Run them and see them fail**

Run: `uv run pytest tests/test_graphkeys.py tests/test_feed.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `app/graphkeys.py` and `app/feed.py`**

- [ ] **Step 4: Run the tests again**

Run: `uv run pytest tests/test_graphkeys.py tests/test_feed.py -v`
Expected: all pass.

- [ ] **Step 5: Write the failing API tests**

These run against live Aura. Use a fixture that sets `RECORDINGS_DIR` to `tmp_path` via `monkeypatch.setenv` before `TestClient(app)`.

```python
def _start(client, call="t1"):
    assert client.post("/events", json={"call": call, "type": "call_started", "ts": time.time(), "src": "agent", "provider": "test"}).status_code == 202

def _has_private(o):
    return any(k.startswith("_") or _has_private(v) for k, v in o.items()) if isinstance(o, dict) else \
           any(_has_private(v) for v in o) if isinstance(o, list) else False

def test_traced_status_logs_nodes_and_hides_ids_from_lena(client):
    _start(client)
    body = client.get("/status/Jonas Bruckner", headers={"X-Call-Id": "t1"}).json()
    assert not _has_private(body)
    q = [e for e in client.get("/calls/t1/events").json() if e["type"] == "query"][0]
    assert q["endpoint"] == "status" and "Beleg:B004" in q["nodes"] and q["ms"] > 0 and q["server_ms"] >= 0

def test_query_without_call_header_logs_nothing(client):
    _start(client)
    client.get("/status/M002")
    assert [e["type"] for e in client.get("/calls/t1/events").json()] == ["call_started"]

def test_bad_call_id_is_400(client):
    assert client.post("/events", json={"call": "../x", "type": "call_started", "ts": 1, "src": "agent"}).status_code == 400

def test_websocket_receives_stamped_events(client):
    with client.websocket_connect("/ws") as ws:
        _start(client)
        assert ws.receive_json()["type"] == "call_started"

def test_snapshot_is_readable_and_closed(client):
    g = client.get("/graph").json(); keys = {n["key"] for n in g["nodes"]}
    assert "Mandant:M002" in keys and "Paragraph:35a" in keys and len(keys) <= 250
    assert all(a in keys and b in keys for a, _, b in g["rels"])

def test_logged_call_writes_node_event(client):  # cleans up its Interaction like test_interaction.py
    _start(client)
    r = client.post("/interaction", json={"mandant": "M002", "zusammenfassung": "Testanruf."}, headers={"X-Call-Id": "t1"})
    w = [e for e in client.get("/calls/t1/events").json() if e["type"] == "node_written"][0]
    assert w["node"]["key"] == f"Interaction:{r.json()['interaction_id']}"
    assert ["Mandant:M002", "CALLED", w["node"]["key"]] in w["rels"]
```

- [ ] **Step 6: Run them and see them fail**

Run: `uv run pytest tests/test_feed_api.py -v`
Expected: FAIL (404 on `/events`).

- [ ] **Step 7: Implement the queries, endpoints and `run_traced`; add `recordings/` to `.gitignore`**

- [ ] **Step 8: Run the whole suite**

Run: `uv run pytest`
Expected: all pass. That includes the old `/status`/`/missing`/`/interaction` tests, which prove the visible response shape is unchanged.

- [ ] **Step 9: Commit**

```bash
git add app/ .gitignore tests/test_graphkeys.py tests/test_feed.py tests/test_feed_api.py
git commit -m "feat(api): per-call event feed with node keys, WebSocket and graph snapshot"
```

---

### Task 4: The agent reports the call and saves its audio

**Files:**
- Create: `voice/feed.py`
- Modify: `voice/agent.py`:
  - `CallState.reporter`
  - `_api` emits tool events
  - `entrypoint` → `AgentServer` + `rtc_session(on_session_end=...)`
  - `record=` set
- Test: `tests/test_reporter.py`

**Interfaces:**
- Consumes: event schema and `POST /events` (Task 3); `_api` and `CallState` (Task 2).
- Produces (`voice/feed.py`):
  - `make_call_id(room: str, now: datetime) -> str` → `"%Y%m%d-%H%M%S-" + slug(room)`. The slug keeps `[A-Za-z0-9_-]`, and the whole id is truncated so it always matches the call-id regex.
  - `class Reporter(call_id: str, api_base: str, post=None)`:
    - `emit(type: str, **payload) -> None` stamps `ts=time.time()` and `src="agent"`. It schedules the POST with a 1 s timeout as an `asyncio` task, keeps a reference, never awaits and never raises.
    - A failure logs one warning per call, not per event: `"Event feed unreachable for call %s: %s"`.
    - `async aclose(timeout: float = 2.0) -> None` waits for pending posts, then gives up.
  - `session_event(name: str, ev) -> tuple[str, dict] | None`, pure:

    | LiveKit event | result |
    |---|---|
    | `user_state_changed` | `("user_state", {"state": ev.new_state})` |
    | `agent_state_changed` | `("agent_state", {"state": ev.new_state})` |
    | `user_input_transcribed` (final only) | `("user_said", {"text": ev.transcript})` |
    | `conversation_item_added` (assistant `ChatMessage` only) | `("agent_said", {"text": item.text_content})` |
    | `metrics_collected` (realtime metrics only) | `("model_metrics", {"ttft_ms": round(ttft*1000) or None if ttft < 0, "duration_ms": ..., "cancelled": ...})` |
    | anything else | `None` |

  - `attach(session, reporter) -> None` registers those five event names. On `close` it emits `call_ended`.
  - `save_recording(report, dest: Path) -> Path | None` copies `report.audio_recording_path` to `dest/audio.ogg` and writes `dest/audio.json` `{"started_ts": report.audio_recording_started_at}`. It returns `None` and writes nothing when there's no recording.
- In `voice/agent.py`:
  - `_api` emits `tool_started` and `tool_done` (with `ms` and `outcome`) through `context.userdata.reporter` when one is set.
  - The entrypoint:
    - builds the call id
    - stores `ctx.proc.userdata["call"] = CallState(call_id, reporter)`
    - emits `call_started` with `provider=describe_provider()`
    - attaches the reporter
    - starts the session with `record={"audio": True, "traces": False, "logs": False, "transcript": False}`
  - `on_session_end(ctx)`:
    - `report = ctx.make_session_report()`
    - `save_recording(report, RECORDINGS_DIR / call_id)`
    - `await reporter.aclose()`
  - `RECORDINGS_DIR` comes from the env, default `recordings`. The agent and API run on the same machine.
- Facts checked in the installed package (7 Dec):
  - `RecorderIO` writes stereo `audio.ogg` into `job_ctx.session_directory`.
  - `recording_started_at` is `time.time()` wall clock.
  - `on_session_end` runs after `session.aclose()` and before the temp folder goes.
  - `agents.AgentServer` is exported.
  - The audio upload to the LiveKit Cloud project still happens with `record` on. That project is the user's own demo project.

- [ ] **Step 1: Write the failing tests**

```python
def test_emit_returns_at_once_when_the_api_hangs():
    async def hang(*a, **kw): await asyncio.sleep(10)
    async def run():
        r = Reporter("c1", "http://x", post=hang)
        t0 = time.monotonic(); r.emit("user_said", text="Hallo"); dt = time.monotonic() - t0
        await r.aclose(timeout=0.05); return dt
    assert asyncio.run(run()) < 0.01

def test_emit_swallows_errors(caplog):
    async def boom(*a, **kw): raise httpx.ConnectError("down")
    async def run():
        r = Reporter("c1", "http://x", post=boom); r.emit("a"); r.emit("b"); await r.aclose()
    asyncio.run(run())
    assert sum("feed" in m.lower() for m in caplog.messages) == 1

@pytest.mark.parametrize("name,ev,want", [
    ("user_input_transcribed", NS(transcript="Hallo", is_final=True), ("user_said", {"text": "Hallo"})),
    ("user_input_transcribed", NS(transcript="Hal", is_final=False), None),
    ("agent_state_changed", NS(new_state="speaking", old_state="thinking"), ("agent_state", {"state": "speaking"})),
    ("conversation_item_added", NS(item=NS(type="message", role="assistant", text_content="Guten Tag")), ("agent_said", {"text": "Guten Tag"})),
    ("conversation_item_added", NS(item=NS(type="message", role="user", text_content="x")), None),
    ("metrics_collected", NS(metrics=NS(type="realtime_model_metrics", ttft=-1, duration=1.2, cancelled=False)),
     ("model_metrics", {"ttft_ms": None, "duration_ms": 1200, "cancelled": False})),
])
def test_session_event_mapping(name, ev, want):
    assert session_event(name, ev) == want

def test_call_id_is_safe_for_folders():
    cid = make_call_id("playground-Ab/c d:é" + "x" * 100, datetime(2026, 12, 9, 10, 15, 0))
    assert cid.startswith("20261209-101500-") and re.fullmatch(r"[A-Za-z0-9_-]{1,80}", cid)

def test_tools_report_start_and_done(monkeypatch):
    got = []
    ctx = FakeContext("c1"); ctx.userdata.reporter = NS(emit=lambda t, **p: got.append((t, p)))
    monkeypatch.setattr(agent.httpx, "AsyncClient", fake_client())
    asyncio.run(agent.status_abfragen(ctx, mandant="M002"))
    assert got[0] == ("tool_started", {"tool": "status_abfragen", "args": {"mandant": "M002"}})
    assert got[1][0] == "tool_done" and got[1][1]["outcome"] == "ok" and got[1][1]["ms"] >= 0

def test_save_recording(tmp_path):
    src = tmp_path / "in.ogg"; src.write_bytes(b"OggS")
    assert save_recording(NS(audio_recording_path=src, audio_recording_started_at=1000.0), tmp_path / "c1")
    assert json.loads((tmp_path / "c1" / "audio.json").read_text())["started_ts"] == 1000.0
    assert save_recording(NS(audio_recording_path=None, audio_recording_started_at=None), tmp_path / "c2") is None
    assert not (tmp_path / "c2").exists()
```

(`NS` = `types.SimpleNamespace`.)

- [ ] **Step 2: Run them and see them fail**

Run: `uv run pytest tests/test_reporter.py -v`
Expected: FAIL with `ModuleNotFoundError: voice.feed`.

- [ ] **Step 3: Implement `voice/feed.py` and wire `voice/agent.py`**

Before wiring, confirm the event field names against `.venv/Lib/site-packages/livekit/agents/voice/events.py`.

- [ ] **Step 4: Run the whole suite**

Run: `uv run pytest`
Expected: all pass.

- [ ] **Step 5: One real call, with the user**

Start the API (`uv run uvicorn app.main:app`) and the agent (`uv run python voice/agent.py dev`). Make a 30-second call in the Agents Playground.

Expected:
- `recordings/<id>/events.jsonl` has `call_started`, `user_said`, `agent_said`, `tool_started`, `query`, `tool_done`, `model_metrics` and `call_ended`.
- `audio.ogg` plays both voices.
- `audio.json` exists.

- [ ] **Step 6: Commit**

```bash
git add voice/ tests/test_reporter.py
git commit -m "feat(voice): report call events to the feed and keep the call recording"
```

---

### Task 5: The stage, an NVL graph that reacts to tool reads

**Files:**
- Create:
  - `stage/package.json`, `stage/tsconfig.json`, `stage/index.html`
  - `stage/vite.config.ts`: proxies `/api` → `http://127.0.0.1:8000` with `ws: true` and the `/api` prefix rewritten away
  - `stage/src/types.ts`, `stage/src/keys.ts`, `stage/src/director.ts`, `stage/src/motion.ts`, `stage/src/graph.ts`, `stage/src/sources.ts`, `stage/src/main.ts`, `stage/src/style.css`
- Test: `stage/test/director.test.ts`, `stage/test/motion.test.ts`
- Modify: `.gitignore` (`stage/node_modules/`, `stage/dist/`)

**Interfaces:**
- Consumes: event schema, `/graph`, `/ws` (Task 3).
- Produces in `types.ts`:
  - `StageEvent` mirrors the schema.
  - `Rel = [string, string, string]`
  - `StageNode = {key, label, caption, status?}`
  - `Effect`:
    ```ts
    {kind:'camera', keys:string[], durationMs:number}
    | {kind:'packet', rel:Rel, delayMs:number}
    | {kind:'pulse', key:string}
    | {kind:'status', key:string, status:string}
    | {kind:'glow', key:string}
    | {kind:'ripple', origin:string, rels:Rel[]}
    | {kind:'addNode', node:StageNode, rels:Rel[]}
    | {kind:'flash', key:string}
    ```
- `keys.ts`: `relId(rel: Rel): string`.
- `director.ts`:
  - `type DirectorState = {seen:Set<string>, shown:Map<string,string>, present:Set<string>}`
  - `initialState(snapshot): DirectorState`
  - `direct(state, ev): Effect[]`, which is pure and mutates only `state`. Rules:
    1. On a `query`: the first event that names a Mandant not yet in `seen` gives `camera` over the event's nodes, `durationMs` 1400. It is always the first effect in the list.
    2. On a `query`: one `packet` per rel, with `delayMs = 90 × depth` (BFS depth from the event's Mandant key, or from the WHY paragraph).
    3. On a `query`: `pulse` for each state `fehlt`.
    4. On a `query`: `status` when a state differs from the status in `shown`. A key with no status in `shown` yet is recorded silently, with no effect.
    5. On a `query`: `glow` for each `Interaction:` key.
    6. On a `why` query: also `ripple` from `Paragraph:<params.paragraph>` over its `VERWEIST_AUF` rels.
    7. On `node_written`: `addNode` if the key isn't in `present`, otherwise `flash`.
    8. Every other type gives `[]`.
- `motion.ts`:
  - `toScreen(p:{x,y}, pan:{x,y}, zoom:number, view:{w,h}): {x,y}`
  - `easeInOut(t)`, `overshoot(t)` (cubic-bezier .34,1.56,.64,1)
  - `class Overlay(canvas, nvl)` with `play(effect)` and a single `requestAnimationFrame` loop
- `graph.ts`:
  - `createGraph(container, snapshot): {nvl, light(keys), setStatus(key, status), addNode(node, rels), fit(keys, ms)}`
  - NVL settings: `renderer:'canvas'`, `disableTelemetry:true`, layout `forceDirected`, background `#0b0f1a`.
- `sources.ts`: `liveSource(onEvent): () => void`. It uses WebSocket `/api/ws` and reconnects every 2 s.
- `main.ts`: with no `?call=`, it loads `/api/graph`, starts live mode, and shows raw `user_said`/`agent_said` lines in small grey text (rehearsal only).

**Motion spec.** These are the "cooler animations" bar and are fixed values:

| Effect | Look |
|---|---|
| Dim start | Every node is drawn at 30% (mixed toward the background). `light(keys)` fades a node to full colour over 500 ms and it stays lit. |
| camera | `nvl.fit(keys, {animated:true})`. Nothing else moves the camera. |
| packet | A glowing comet: 9 px head, 220 ms fading trail, the colour of the target node's label, 520 ms per edge with `easeInOut`. The target node lights up when the packet lands. |
| pulse | 3 expanding rings from the node radius to 3× it, 1.2 s each, `#ff5d5d`, alpha 0.8 → 0. The node keeps a slow red breath, period 2 s, as long as it is shown as `fehlt`. |
| status (→ vorhanden) | Colour morph red → `#3ecf8e` over 600 ms, a 10-particle green sparkle, and the breath stops. |
| ripple | A shockwave ring from § 35a (700 ms), then `VERWEIST_AUF` edges light one hop at a time, 140 ms apart, each with an amber packet outward. Reached paragraphs flare `#ffb547`. |
| addNode | The node drops from above the viewport to its position in 700 ms with `overshoot`, then 16 `#ff6bcb` particles burst. The `CALLED` edge draws itself from Jonas to the node over 400 ms. |
| glow | A pink halo pulses twice, 900 ms each. |
| flash | A white rim, 300 ms. |

Text sizes at 1080p: node captions ≥ 18 px at the zoom the camera fits to Jonas's neighbourhood. Fonts: Inter (or the system sans) for captions; JetBrains Mono / `ui-monospace` for numbers.

- [ ] **Step 1: Scaffold**

Run: `npm create vite@latest stage -- --template vanilla-ts`
Then run: `npm --prefix stage i @neo4j-nvl/base` and `npm --prefix stage i -D vitest`
Then add the `test` script `vitest run`.
Expected: `npm --prefix stage run build` succeeds on the template.

- [ ] **Step 2: Write the failing tests**

```ts
// stage/test/director.test.ts
const q = (o: Partial<StageEvent> = {}): StageEvent => ({ call:'c', seq:3, t:4.2, ts:0, src:'api', type:'query',
  endpoint:'status', query:'STATUS', params:{mandant:'Jonas Brückner'}, ms:120, server_ms:20,
  nodes:['Mandant:M002','Fall:F002','Beleg:B004','Beleg:B005','Interaction:I003'],
  rels:[['Mandant:M002','HAT_FALL','Fall:F002'],['Fall:F002','HAT_BELEG','Beleg:B004'],['Fall:F002','HAT_BELEG','Beleg:B005'],['Mandant:M002','CALLED','Interaction:I003']],
  states:{'Beleg:B004':'fehlt','Beleg:B005':'fehlt'}, ...o } as StageEvent)
const fresh = () => initialState({nodes:[{key:'Beleg:B004',label:'Beleg',caption:'',status:'fehlt'}], rels:[]})

test('first read of a client flies the camera to the nodes read', () =>
  expect(direct(fresh(), q())[0]).toEqual({kind:'camera', keys:q().nodes, durationMs:1400}))
test('a second read of the same client leaves the camera alone', () => {
  const s = fresh(); direct(s, q()); expect(direct(s, q()).some(e => e.kind === 'camera')).toBe(false) })
test('packets run outward: deeper hops start later', () => {
  const p = direct(fresh(), q()).filter(e => e.kind === 'packet') as any[]
  const d = (r: string) => p.find(e => e.rel[1] === r).delayMs
  expect(d('HAT_FALL')).toBeLessThan(d('HAT_BELEG')) })
test('missing receipts pulse', () =>
  expect(direct(fresh(), q()).filter(e => e.kind === 'pulse').map((e: any) => e.key).sort()).toEqual(['Beleg:B004','Beleg:B005']))
test('a receipt read as vorhanden turns green; an unchanged one does not', () => {
  const fx = direct(fresh(), q({states:{'Beleg:B004':'vorhanden','Beleg:B005':'fehlt'}}))
  expect(fx.filter(e => e.kind === 'status')).toEqual([{kind:'status', key:'Beleg:B004', status:'vorhanden'}]) })
test('reading a past call makes it glow', () =>
  expect(direct(fresh(), q())).toContainEqual({kind:'glow', key:'Interaction:I003'}))
test('why ripples along VERWEIST_AUF only', () => {
  const r = direct(fresh(), q({endpoint:'why', params:{paragraph:'35a'}, nodes:['Paragraph:35a','Paragraph:35','Fall:F002'],
    rels:[['Paragraph:35a','VERWEIST_AUF','Paragraph:35'],['Fall:F002','GOVERNED_BY','Paragraph:35a']], states:{}}))
    .find(e => e.kind === 'ripple') as any
  expect(r.origin).toBe('Paragraph:35a'); expect(r.rels).toEqual([['Paragraph:35a','VERWEIST_AUF','Paragraph:35']]) })
test('a written call drops in once; the same key again only flashes', () => {
  const s = fresh(); const w = {type:'node_written', node:{key:'Interaction:u1',label:'Interaction',caption:'09.12.2026'},
    rels:[['Mandant:M002','CALLED','Interaction:u1']]} as any
  expect(direct(s, w)[0].kind).toBe('addNode'); expect(direct(s, w)).toEqual([{kind:'flash', key:'Interaction:u1'}]) })
test('events without graph meaning make no effects', () =>
  expect(direct(fresh(), {type:'agent_state', state:'speaking'} as any)).toEqual([]))
test('no effect names a node the event did not name', () => {
  const ev = q(); const named = new Set(ev.nodes)
  for (const e of direct(fresh(), ev)) for (const k of keysOf(e)) expect(named.has(k)).toBe(true) })
```

`keysOf(effect)` is a small exported helper in `director.ts`.

```ts
// stage/test/motion.test.ts
test('overshoot ends at 1 and goes past it on the way', () => {
  expect(overshoot(1)).toBeCloseTo(1); expect(Math.max(...[...Array(50)].map((_, i) => overshoot(i / 49)))).toBeGreaterThan(1) })
test('toScreen puts the pan point in the middle', () =>
  expect(toScreen({x:10,y:20},{x:10,y:20},2,{w:1920,h:1080})).toEqual({x:960,y:540}))
test('toScreen scales distance by zoom', () =>
  expect(toScreen({x:11,y:20},{x:10,y:20},2,{w:1920,h:1080}).x).toBe(962))
```

- [ ] **Step 3: Run them and see them fail**

Run: `npm --prefix stage test`
Expected: FAIL (modules missing).

- [ ] **Step 4: Implement `types.ts`, `keys.ts`, `director.ts`, `motion.ts`**

Then run: `npm --prefix stage test`
Expected: all pass.

- [ ] **Step 5: Implement `graph.ts`, `sources.ts`, `main.ts` and `style.css`, and check `toScreen` against NVL**

Draw a debug ring on Jonas's position at three zoom levels. It must stay centred on the node.

If NVL's mapping differs from `(p − pan) × zoom + view/2`, fix `toScreen` and its tests to match. Log a `Ruling:`.

- [ ] **Step 6: Live check with real queries**

Run the API and `npm --prefix stage run dev`, and open `http://localhost:5173` at 1920×1080. Then send:

```powershell
curl.exe -s -X POST http://127.0.0.1:8000/events -H "Content-Type: application/json" -d '{\"call\":\"dev-check\",\"type\":\"call_started\",\"ts\":0,\"src\":\"agent\"}'
```
```powershell
curl.exe -s "http://127.0.0.1:8000/status/Jonas%20Br%C3%BCckner" -H "X-Call-Id: dev-check"
```
```powershell
curl.exe -s "http://127.0.0.1:8000/why/35a" -H "X-Call-Id: dev-check"
```

Expected:
- The camera flies to Jonas, packets run to the case and its receipts, and B004/B005 pulse red.
- The `why` call ripples from § 35a.
- Captions are readable from 3 m away on a laptop screen.

Delete `recordings/dev-check` afterwards. It is a check, not a recording.

- [ ] **Step 7: Commit**

```bash
git add stage/ .gitignore
git commit -m "feat(stage): dark NVL stage with packets, pulses, ripple and drop-in node"
```

---

### Task 6: Bilingual subtitles

**Files:**
- Create: `story/jonas_lines.json`, `scripts/subtitles.py`, `stage/src/subtitles.ts`
- Modify: `stage/src/main.ts`, `.env.example` (`AZURE_TRANSLATOR_KEY=`, `AZURE_TRANSLATOR_REGION=`)
- Test: `tests/test_subtitles.py`, `stage/test/subtitles.test.ts`

**Interfaces:**
- Consumes: `recordings/<call>/events.jsonl` (Task 3).
- Produces:
  - `recordings/<call>/subtitles.json` = `[{who: "jonas"|"lena", start: float, end: float, de: str, en: str}]` on the call clock.
  - Pure functions in `scripts/subtitles.py`:
    - `build_lines(events) -> list[dict]` → `{who, start, end, de}`. Each `user_said`/`agent_said` binds to the latest not-yet-bound `user_state`/`agent_state` `speaking` at or before it. `end` is the next state event for that speaker that isn't `speaking`, or else the transcript's `t`.
    - `match_script(asr_lines, script) -> list[int | None]`: greedy and monotonic, never going backwards in the script. The ratio is `difflib.SequenceMatcher` on folded text (lowercase, umlauts folded as in `app/queries._fold`, punctuation stripped), and a match needs ≥ 0.6.
    - `translate(texts, key, region, post=httpx.post) -> list[str]`: one call to `https://api.cognitive.microsofttranslator.com/translate?api-version=3.0&from=de&to=en`, with headers `Ocp-Apim-Subscription-Key` and `Ocp-Apim-Subscription-Region` and body `[{"Text": t}]`. A non-200 raises `TranslatorError(f"Translator answered {status}")`, never including the key.
  - CLI: `uv run python scripts/subtitles.py <call_id> --part call1|call2`.
    - It writes the file only when everything succeeded.
    - It prints `unscripted: "<asr text>" at <t>s` for unmatched Jonas lines.
    - On failure it exits 1.
  - `stage/src/subtitles.ts`: `activeLines(lines, t): Line[]`, plus a renderer.
    - German 44 px, weight 600, `#ffffff`. English 34 px, `#b8c4d6`, below it.
    - Bottom-centred, max width 1500 px, on a 70% `#0b0f1a` band.
    - A speaker tag dot: Jonas `#4f8cff`, Lena `#2fd4e6`.
- `story/jonas_lines.json`, exact copy (the caller script is this file; `cue` says which beat it should trigger):

```json
{
  "call1": [
    {"de": "Hallo, hier ist Jonas Brückner.", "en": "Hi, this is Jonas Brückner.", "cue": "name"},
    {"de": "Ich wollte mal hören, wie es um meine Steuererklärung für 2025 steht.", "en": "I wanted to check where my 2025 tax return stands.", "cue": "status_abfragen; Lena mentions the invoice from the earlier call"},
    {"de": "Ja, genau, die Rechnung fürs Badezimmer. Bringt die mir eigentlich überhaupt etwas?", "en": "Right, the bathroom invoice. Is it actually worth anything to me?", "cue": "paragraph_erklaeren 35a"},
    {"de": "Gut zu wissen. Und meine Fahrten zur Arbeit, zählen die auch?", "en": "Good to know. And my commute to work, does that count too?", "cue": "commute proof missing, § 9"},
    {"de": "Okay, dann schicke ich Ihnen beides. Bis wann brauchen Sie das?", "en": "Okay, I'll send you both. When do you need them by?", "cue": "deadlines"},
    {"de": "Alles klar, vielen Dank. Tschüss!", "en": "Got it, thanks a lot. Bye!", "cue": "anruf_protokollieren, node drops in"}
  ],
  "call2": [
    {"de": "Hallo, Jonas Brückner nochmal.", "en": "Hi, Jonas Brückner again.", "cue": "name"},
    {"de": "Ich hatte Ihnen beim letzten Mal versprochen, alles zu schicken. Ist es angekommen?", "en": "Last time I promised to send everything. Has it arrived?", "cue": "status read: call-1 node glows, B004 green, B005 red"},
    {"de": "Oh, den Fahrtkostennachweis schicke ich heute noch. Danke, tschüss!", "en": "Oh, I'll send the commute proof today. Thanks, bye!", "cue": "anruf_protokollieren"}
  ]
}
```

- [ ] **Step 1: Write the failing tests**

```python
def ev(type, t, **p): return {"type": type, "t": t, **p}

def test_lena_line_starts_when_she_starts_speaking():
    assert build_lines([ev("agent_state", 1.0, state="speaking"), ev("agent_state", 4.0, state="listening"),
                        ev("agent_said", 4.1, text="Guten Tag.")]) == [{"who": "lena", "start": 1.0, "end": 4.0, "de": "Guten Tag."}]

def test_jonas_line_matches_the_script_despite_asr_spelling():
    script = json.loads(Path("story/jonas_lines.json").read_text(encoding="utf-8"))["call1"]
    assert match_script(["Ich wollte mal hören wie es um meine Steuer Erklärung für 2025 steht"], script) == [1]

def test_unscripted_utterance_gets_no_line():
    script = json.loads(Path("story/jonas_lines.json").read_text(encoding="utf-8"))["call1"]
    assert match_script(["Ähm ja"], script) == [None]

def test_matching_never_goes_backwards():
    script = [{"de": "Eins zwei drei"}, {"de": "Vier fünf sechs"}]
    assert match_script(["vier fünf sechs", "eins zwei drei"], script) == [1, None]

def test_translator_request_shape():
    seen = {}
    def post(url, params, headers, json, timeout):
        seen.update(params=params, headers=headers, json=json)
        return httpx.Response(200, json=[{"translations": [{"text": "Good day."}]}], request=httpx.Request("POST", url))
    assert translate(["Guten Tag."], "k", "swedencentral", post=post) == ["Good day."]
    assert seen["params"]["from"] == "de" and seen["params"]["to"] == "en"
    assert seen["headers"]["Ocp-Apim-Subscription-Region"] == "swedencentral" and seen["json"] == [{"Text": "Guten Tag."}]

def test_translator_failure_writes_no_file(tmp_path):
    d = tmp_path / "c1"; d.mkdir()
    (d / "events.jsonl").write_text(
        json.dumps({"type": "agent_state", "t": 0.5, "state": "speaking"}) + "\n"
        + json.dumps({"type": "agent_said", "t": 1.0, "text": "Guten Tag."}) + "\n", encoding="utf-8")
    def failing(*a, **kw): raise TranslatorError("Translator answered 401")
    assert main(["c1", "--part", "call1"], root=tmp_path, translate=failing) == 1
    assert not (tmp_path / "c1" / "subtitles.json").exists()
```

```ts
test('a line shows from its start to its end', () => {
  const l = [{who:'lena', start:1, end:4, de:'a', en:'b'}]
  expect(activeLines(l, 0.9)).toEqual([]); expect(activeLines(l, 2)).toEqual(l); expect(activeLines(l, 4.01)).toEqual([]) })
```

- [ ] **Step 2: Run them and see them fail**

Run: `uv run pytest tests/test_subtitles.py -v` and `npm --prefix stage test`
Expected: FAIL (modules missing).

- [ ] **Step 3: Implement `scripts/subtitles.py`, `story/jonas_lines.json` and `stage/src/subtitles.ts`**

`main(argv, root=Path(os.environ.get("RECORDINGS_DIR", "recordings")), translate=translate) -> int`

- [ ] **Step 4: Run the tests again**

Run: `uv run pytest` and `npm --prefix stage test`
Expected: all pass.

- [ ] **Step 5: Translate a real call, with the user**

This step needs the user to have created the Translator resource (free tier) and put its key and region in `.env`.

Run: `uv run python scripts/subtitles.py <the Task 4 call id> --part call1`
Expected: `subtitles.json` is written, and the English reads naturally.

- [ ] **Step 6: Commit**

```bash
git add story/ scripts/subtitles.py stage/src/subtitles.ts stage/src/main.ts stage/test/subtitles.test.ts tests/test_subtitles.py .env.example
git commit -m "feat(stage): German and English subtitles from the script and Azure Translator"
```

---

### Task 7: Replay with audio and camera direction

**Files:**
- Create: `stage/src/replay.ts`, `stage/src/direction.ts`, `stage/direction/.gitkeep`, `scripts/check_sync.py`
- Modify:
  - `stage/src/main.ts`: `?call=<id>` → replay
  - `app/main.py`: `GET`/`PUT /calls/{call}/positions`, JSON ≤ 1 MB, stored as `positions.json`
- Test: `stage/test/replay.test.ts`, `stage/test/direction.test.ts`, `tests/test_check_sync.py`, `tests/test_feed_api.py` (positions round trip)

**Interfaces:**
- Consumes:
  - `/calls/{call}/events|graph|audio|subtitles` (Task 3, Task 6)
  - `audio.json` `started_ts` (Task 4)
  - `direct` and `Overlay` (Task 5)
- Produces:
  - `replay.ts`:
    - `class ReplayClock(audio: HTMLAudioElement | null, offsetS: number, now = () => performance.now())`, with `time(): number` (call clock seconds), `play()`, `pause()` and `seek(t)`.
    - `offsetS = audio.started_ts − call started_ts`, so the call clock = `audio.currentTime + offsetS`.
    - With no audio, it runs on `now()` and `main.ts` shows a "no audio" banner.
  - `dueEvents(events, from: number, to: number): StageEvent[]` returns events with `from < t ≤ to` in seq order.
  - Seeking backwards rebuilds: a fresh `DirectorState` from the snapshot, then every event up to `t` is applied without animation.
  - Keys:

    | Key | Action |
    |---|---|
    | Space | play/pause |
    | R | restart |
    | P | `PUT` current node positions |
    | H | hide HUD |
    | ← / → | ±5 s |

  - Layout is stable per call: when `positions.json` exists, NVL starts from those positions and the force layout is turned off. Check the exact NVL call in `.claude/skills/neo4j-nvl-skill/references/api-surface.md`.
  - `direction.ts`: `type Direction = {carry_status_from?: string, start_at?: number, camera?: {seq:number, fit:string[], ms?:number}[]}` loaded from `stage/direction/<call>.json` (optional).
    - `applyDirection(effects, ev, dir): Effect[]` replaces only `camera` effects for the matching seq, or adds one camera effect there. It never adds or removes any other kind.
    - `carriedStatus(prevEvents): Map<string,string>` gives the last `states` seen in the earlier call's `query` events. It overrides snapshot statuses at replay start, so in call 2 B004 is red until Lena reads it.
- `scripts/check_sync.py`:
  - `onsets(samples: np.ndarray, rate: int, threshold_db=-35.0, min_gap_s=0.3) -> list[float]`
  - CLI `<call_id>` decodes `audio.ogg` with PyAV and takes the agent channel. Confirm which channel is the agent's (input vs output) in `recorder_io.py`'s encode thread.
  - It compares each `agent_state speaking` (converted to audio time) to the nearest onset after it, prints median/max ms, and exits 0 when the median is ≤ 100 ms.

- [ ] **Step 1: Write the failing tests**

```ts
test('the call clock follows the audio plus offset', () => {
  const a = {currentTime: 3, paused: false} as any
  expect(new ReplayClock(a, 1.5).time()).toBeCloseTo(4.5) })
test('without audio the clock runs on wall time', () => {
  let ms = 0; const c = new ReplayClock(null, 0, () => ms); c.play(); ms = 2500; expect(c.time()).toBeCloseTo(2.5) })
test('due events are the ones inside the window, in order', () =>
  expect(dueEvents([{seq:2,t:2},{seq:1,t:1},{seq:3,t:3}] as any, 1, 3).map(e => e.seq)).toEqual([2, 3]))
test('direction changes only the camera', () => {
  const fx = [{kind:'camera', keys:['a'], durationMs:1400}, {kind:'pulse', key:'b'}] as Effect[]
  const out = applyDirection(fx, {seq:7} as any, {camera:[{seq:7, fit:['c'], ms:900}]})
  expect(out).toEqual([{kind:'camera', keys:['c'], durationMs:900}, {kind:'pulse', key:'b'}]) })
test('direction can add a camera move but nothing else', () =>
  expect(applyDirection([], {seq:9} as any, {camera:[{seq:9, fit:['x']}]})).toEqual([{kind:'camera', keys:['x'], durationMs:1400}]))
test('status carries over from the earlier call', () =>
  expect(carriedStatus([{type:'query', states:{'Beleg:B004':'fehlt'}}, {type:'query', states:{'Beleg:B005':'fehlt'}}] as any))
    .toEqual(new Map([['Beleg:B004','fehlt'],['Beleg:B005','fehlt']])))
```

```python
def test_onsets_find_tones_after_silence():
    rate = 16000; x = np.zeros(rate * 3, dtype=np.float32)
    for s in (1.0, 2.5):
        i = int(s * rate); x[i:i + 4000] = 0.3 * np.sin(np.arange(4000) / 4)
    assert [round(o, 2) for o in onsets(x, rate)] == [1.0, 2.5]
```

Add a positions round-trip test to `tests/test_feed_api.py`. A `PUT` body of 1.5 MB → 413.

- [ ] **Step 2: Run them and see them fail**

Run: `npm --prefix stage test` and `uv run pytest tests/test_check_sync.py tests/test_feed_api.py -v`
Expected: FAIL (modules or routes missing).

- [ ] **Step 3: Implement**

- [ ] **Step 4: Run the tests again**

Run: `npm --prefix stage test` and `uv run pytest`
Expected: all pass.

- [ ] **Step 5: Real replay, with the user**

1. Open `http://localhost:5173/?call=<Task 4 call id>`.
2. Press P once the layout looks good, then reload.
3. Run `uv run python scripts/check_sync.py <id>`.

Expected:
- After the reload the same layout comes back.
- Lena's subtitles and her voice line up by ear.
- `check_sync` reports a median ≤ 100 ms.

- [ ] **Step 6: Commit**

```bash
git add stage/ app/main.py scripts/check_sync.py tests/test_check_sync.py tests/test_feed_api.py
git commit -m "feat(stage): replay a recorded call in sync with its audio, with camera direction"
```

---

### Task 8: Story beats fire — prompt rules, beat check, runbook

**Files:**
- Modify: `voice/agent.py` (INSTRUCTIONS), `tests/test_voice_prompt.py`, `README.md` (link to `docs/STAGE.md`)
- Create: `scripts/beats.py`, `docs/STAGE.md`
- Test: `tests/test_beats.py`

**Interfaces:**
- Consumes: events (Task 3/4), `story/jonas_lines.json` (Task 6), `post_arrives`/`reset_demo` (Task 1).
- Prompt lines to add after the memory line, exact copy:
  - `Fragt der Anrufer, ob sich etwas steuerlich lohnt oder was ein Paragraph bringt, rufe paragraph_erklaeren auf – auch wenn der Paragraph schon im Status stand.`
  - `Fragt der Anrufer, ob Unterlagen angekommen sind, rufe status_abfragen auf und gleiche das Ergebnis mit dem ab, was er beim letzten Anruf angekündigt hat.`
  - `Nennt der Status eine Kanzlei-Frist und eine gesetzliche Abgabefrist, nenne beide.`
- `scripts/beats.py`: `check_beats(events, part: "call1"|"call2") -> list[tuple[str, bool]]`. CLI `<call_id> --part ...` prints ✓/✗ per beat and exits 1 if any beat is missing. Beats:
  - call1:
    - `status read`: a `query` with `endpoint=status` naming `Mandant:M002`
    - `earlier call in the answer`: that query names `Interaction:I003`
    - `§ 35a explained`: `why` with `params.paragraph == "35a"`
    - `commute`: `why` 9, or a `missing` query naming `Beleg:B005`
    - `deadline said`: an `agent_said` containing "März" or "Januar"
    - `call logged`: `node_written`
  - call2:
    - `status read`
    - `invoice arrived`: some query `states["Beleg:B004"] == "vorhanden"`
    - `commute still missing`: `states["Beleg:B005"] == "fehlt"`
    - `call-1 memory read`: a query naming an `Interaction:` key not starting with `Interaction:I0`
    - `call logged`
- `docs/STAGE.md` runbook:
  1. Start the API, the agent (`REALTIME_PROVIDER=azure`) and the stage.
  2. Run `reset_demo` before call 1 **only**.
  3. Record call 1 reading `story/jonas_lines.json` → `beats --part call1`. Retake if ✗.
  4. Run `post_arrives`.
  5. Record call 2 **at least one day later** → `beats --part call2`. Never reset between the calls.
  6. Run `subtitles` for each call.
  7. Write `stage/direction/<call2>.json` with `carry_status_from: <call1>`.
  8. Run `check_sync`.
  9. Screen-record the replay at 1920×1080 (e.g. OBS window capture of the stage, audio from the tab).
  10. Do a short live cut of the Aura console with the DEMO.md receipt query.
- Rewrite `docs/STAGE.md` against the actual commands once all tasks are in.

- [ ] **Step 1: Write the failing tests**

```python
def test_prompt_sends_worth_questions_to_paragraph_erklaeren():
    line = next(l for l in agent.INSTRUCTIONS.splitlines() if "lohnt" in l)
    assert "paragraph_erklaeren" in line

def test_prompt_checks_arrivals_against_the_last_call():
    line = next(l for l in agent.INSTRUCTIONS.splitlines() if "angekommen" in l)
    assert "status_abfragen" in line and "letzten Anruf" in line

def test_all_call1_beats_found():
    evs = [{"type": "query", "endpoint": "status", "params": {}, "nodes": ["Mandant:M002", "Interaction:I003"], "states": {}},
           {"type": "query", "endpoint": "why", "params": {"paragraph": "35a"}, "nodes": [], "states": {}},
           {"type": "query", "endpoint": "missing", "params": {}, "nodes": ["Beleg:B005"], "states": {}},
           {"type": "agent_said", "text": "Bitte bis zum fünfzehnten Januar."},
           {"type": "node_written", "node": {"key": "Interaction:u1"}}]
    assert all(ok for _, ok in check_beats(evs, "call1"))

def test_missing_beat_is_reported():
    assert dict(check_beats([], "call2"))["invoice arrived"] is False
```

- [ ] **Step 2: Run them and see them fail**

Run: `uv run pytest tests/test_voice_prompt.py tests/test_beats.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement the prompt lines, `scripts/beats.py`, `docs/STAGE.md` and the README link**

- [ ] **Step 4: Run the whole suite**

Run: `uv run pytest`
Expected: all pass.

- [ ] **Step 5: Rehearsal calls, with the user**

Do at least one full call 1 and call 2 rehearsal.

Expected: `beats` shows ✓ for every beat. If one fails, tune the prompt or a tool description, then re-rehearse. Log each change as a `Ruling:`.

- [ ] **Step 6: Commit**

```bash
git add voice/agent.py tests/test_voice_prompt.py scripts/beats.py tests/test_beats.py docs/STAGE.md README.md
git commit -m "feat(story): prompt rules and a beat check so every story beat fires"
```

---

### Task 9: Words light nodes

This is the second thing to cut if time runs short.

**Files:**
- Create: `stage/src/words.ts`
- Modify: `stage/src/director.ts` (an `agent_said` produces `flash` effects), `stage/src/main.ts`
- Test: `stage/test/words.test.ts`

**Interfaces:**
- Consumes: `query` events (node keys), `subtitles.json` line times (Task 6), and `StageNode.caption` from the snapshot.
- Produces:
  - `fold(s): string`: the same folding as `app/queries._fold`, plus punctuation turned into spaces.
  - `germanNumber(n: number): string` for 1–99, e.g. `9 → "neun"`, `19 → "neunzehn"`, `35 → "fünfunddreißig"`, `32 → "zweiunddreißig"`.
  - `aliases(node: StageNode, kurzname?: string): string[]`:
    - Beleg: its caption (art).
    - Frist: the month name of its date.
    - Paragraph: `"paragraph " + germanNumber(num) + (suffix ? " " + suffix : "")`, plus its `kurzname` when the snapshot has one (add `kurzname` to the SNAPSHOT node map in this task).
  - `spokenHits(text, candidates: StageNode[]): {key, index}[]`: whole-word matches on folded text, so "neunzehn" never hits "neun".
  - `flashTimes(text, start, end, hits): {key, t}[]`: `t = start + (index / text.length) × (end − start)`.
    - This is the builder's call. Realtime gives no word timestamps, so the moment is placed by where the word sits in the real line. The node and the line are real; only the moment inside the line is estimated.
  - The director keeps the nodes of the most recent `query` as candidates.
  - In replay, flashes are scheduled with `flashTimes`. In live mode they fire on `agent_said`.

- [ ] **Step 1: Write the failing tests**

```ts
const B004 = {key:'Beleg:B004', label:'Beleg', caption:'Handwerkerrechnung'}
const P9 = {key:'Paragraph:9', label:'Paragraph', caption:'§ 9'}
const P35a = {key:'Paragraph:35a', label:'Paragraph', caption:'§ 35a'}
test('umlaut spellings fold alike', () => expect(fold('Brückner')).toBe(fold('Brueckner')))
test('german numbers', () => expect([9, 19, 35, 32].map(germanNumber)).toEqual(['neun','neunzehn','fünfunddreißig','zweiunddreißig']))
test('a receipt named in the line is hit', () =>
  expect(spokenHits('Es fehlt noch die Handwerkerrechnung.', [B004]).map(h => h.key)).toEqual(['Beleg:B004']))
test('paragraph thirty-five a is hit', () =>
  expect(spokenHits('Nach Paragraph fünfunddreißig a EStG', [P9, P35a]).map(h => h.key)).toEqual(['Paragraph:35a']))
test('nineteen does not light nine', () => expect(spokenHits('Paragraph neunzehn', [P9])).toEqual([]))
test('flash time follows the word position', () =>
  expect(flashTimes('abcdefghij', 10, 20, [{key:'k', index:5}])).toEqual([{key:'k', t:15}]))
```

- [ ] **Step 2: Run them and see them fail**

Run: `npm --prefix stage test`
Expected: FAIL.

- [ ] **Step 3: Implement it and add `kurzname` to the SNAPSHOT node map**

Then run: `uv run pytest tests/test_feed_api.py`
Expected: still green.

- [ ] **Step 4: Run the tests again**

Run: `npm --prefix stage test` and `uv run pytest`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add stage/ app/queries.py
git commit -m "feat(stage): nodes flash when Lena names them"
```

---

### Task 10: Hop strip

This is the first thing to cut if time runs short; the timings can go on a slide instead.

**Files:**
- Create: `stage/src/hops.ts`
- Modify: `stage/src/main.ts`
- Test: `stage/test/hops.test.ts`

**Interfaces:**
- Consumes: `call_started.provider`, `tool_done`, `query`, `node_written`, `model_metrics` (Tasks 3–4).
- Produces: `type Hop = {label: string, ms: number | null}`. `hopsForTurn(events, toolDoneSeq): Hop[]` builds, for the tool call that ended at `toolDoneSeq`:
  1. `providerLabel(call_started.provider)`: the `ttft_ms` of the first `model_metrics` after that `tool_done`, or `null`.
     - `providerLabel("azure (deployment gpt-realtime-mini)")` → `"Azure OpenAI · gpt-realtime-mini"`
     - `providerLabel("openai (gpt-realtime-2)")` → `"OpenAI · gpt-realtime-2"`
  2. `"Tool <name>"`: `tool_done.ms`.
  3. `"API + Cypher"`: the matching `query`/`node_written` `ms`, i.e. the last such event before `toolDoneSeq` with `ts` inside the tool's window; `null` if none.
  4. `"Aura (server)"`: its `server_ms`, or `null`.
  - A `null` renders without a number, never as 0 and never as a guess.
- Look: a strip at the top, 64 px high. Chips light up left to right as hops arrive. Label 22 px, number in mono 28 px.

- [ ] **Step 1: Write the failing tests**

```ts
const evs = [
  {seq:0, type:'call_started', provider:'azure (deployment gpt-realtime-mini)', ts:0},
  {seq:5, type:'tool_started', tool:'status_abfragen', ts:10.0},
  {seq:6, type:'query', endpoint:'status', ms:140, server_ms:22, ts:10.02},
  {seq:7, type:'tool_done', tool:'status_abfragen', ms:180, outcome:'ok', ts:10.18},
  {seq:8, type:'model_metrics', ttft_ms:610, ts:11.0}] as any
test('four measured hops', () => expect(hopsForTurn(evs, 7)).toEqual([
  {label:'Azure OpenAI · gpt-realtime-mini', ms:610}, {label:'Tool status_abfragen', ms:180},
  {label:'API + Cypher', ms:140}, {label:'Aura (server)', ms:22}]))
test('a hop that was not measured has no number', () =>
  expect(hopsForTurn(evs.slice(0, 4), 7)[0].ms).toBeNull())
```

- [ ] **Step 2: Run them and see them fail**

Run: `npm --prefix stage test`
Expected: FAIL.

- [ ] **Step 3: Implement and render**

- [ ] **Step 4: Run the tests again**

Run: `npm --prefix stage test`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add stage/
git commit -m "feat(stage): hop strip with measured timings for each tool turn"
```

---

## Not in this plan

The slide deck and the animated cast get their own design after the recording. The user asked on 7 Dec for **cooler animations and characters** than the flat SVG sketch, and that request goes into that design. This plan raises the bar only for the graph view's own motion (the Task 5 motion spec).
