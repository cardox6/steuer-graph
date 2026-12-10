# Talk stage, part 1: live graph view, event feed and replay — design

Talk: "Your Graph Has a Voice: Real-Time Voice Agents on Neo4j and Azure",
Azure Meetup Berlin, 15 Dec 2026, 25 minutes. This document covers the part of
the talk production that everything else waits on: the graph view that the demo
video is made from. The slide deck gets its own short design after the video is
recorded.

## Intent

The talk's closing line is **"The agent forgets. The graph remembers."** The demo
video is where the audience sees that happen: Jonas Brückner calls Lena, and the
Neo4j graph reacts to each question while she talks. Data travels from his voice,
through a tool and a fixed Cypher query, into the graph and back out as her
answer. At the end the call lands as a new node, and in a second call, days later,
Lena (who remembers nothing herself) reads it back.

The video has to be **epic, fun and easy to follow** from the back of a room, and
it has to be **honest**: every flash on screen comes from something that really
happened in a real call. Neo4j people will be in the room, so the graph must look
like Neo4j.

The talk's arc (agreed): cold open with Jonas → Lena without memory forgets him →
nodes fly in and become her graph brain → giving the graph a voice (three pipeline
types, every hop on an Azure map with timings, "Cypher for the ear") → how Lena
thinks (fixed tools) → **this demo video** → production lessons → close.

## Goals

1. **Event feed.** While a call runs, the agent and the API report every step as
   a timestamped event: what the caller said, what Lena said, which tool ran with
   which parameter, which fixed query ran and how long it took, the ids of the
   nodes the answer was built from, and nodes written. One clock for all events.
2. **Live view.** A browser page that draws the SteuerGraph graph with Neo4j's
   own visualization library (NVL) and animates it from the event feed:
   - starts with the graph dimmed; the camera flies to Jonas when his client node
     is first read;
   - packets travel along the real relationships a tool read
     (Jonas → case → receipts / deadline / paragraphs);
   - missing receipts (`status: 'fehlt'`) pulse red;
   - when § 35a is explained, the citation network ripples outward from it
     (`VERWEIST_AUF`);
   - when the call is logged, the new `Interaction` node drops in and links to
     Jonas;
   - in call 2, the earlier `Interaction` node lights up when it is read back;
   - **words light nodes:** when Lena's spoken text names a node the last tool
     returned (a receipt, a paragraph, a deadline), that node flashes as she says
     it. Matching must tolerate umlaut spellings, like the API's name matching.
3. **Bilingual subtitles.** Each line (caller and Lena) shows German on top and
   English underneath, appearing as the line is spoken.
4. **Hop strip.** A thin strip at the top showing the hops of the current
   question (Azure model → tool → API → Cypher → Aura) with the measured time of
   each. Only real measurements; a hop that can't be measured is shown without a
   number, never with a guess.
5. **Replay.** Each call's event log is saved together with the call audio (both
   sides). The view can replay a saved call in sync with its audio, as often as
   needed, so the camera, zooms and pacing can be tuned and screen-recorded
   without making the call again. Camera direction per beat lives in a small
   config file, not in code.
6. **Story prep for the recording.**
   - Move Jonas's seeded data to a believable December timeline: the filing
     deadline for his 2025 return must match the real German rules for
     advised taxpayers (check the current rule, don't assume), and his seeded
     past calls move from August to recent weeks. `scripts/reset_demo.py` keeps
     working.
   - Write the caller script (German, with English) following the story below.
   - Caller-facing tools get a ceiling of 8 seconds with a short spoken fallback
     line (today they wait up to 10 s with no line).

### The story the recording follows

Call 1: Jonas renovated his bathroom and is unsure what's still needed for his
2025 tax return. He asks where things stand; Lena finds his case and refers to
his earlier call ("last time you said you'd post the craftsman invoice").
Jonas: is that invoice even worth anything? → Lena explains § 35a (the citation
burst). Jonas asks about his commute → the travel-cost proof is missing too, § 9.
He promises to send both and asks about the deadline → Lena gives it. Goodbye →
the call lands as a node. Call 2, days later: "I posted everything, did you get
it?" → Lena reads back the summary she wrote in call 1.

Only Jonas's lines are scripted. Lena answers live.

### Between the calls (decided by the user)

A small script plays "the office opens the post" between call 1 and call 2: it
marks the craftsman invoice (B004) as received and leaves the travel-cost proof
(B005) missing. `scripts/reset_demo.py` undoes it. Call 2 is recorded at least a
day after call 1, so the dates Lena reads back are real. In call 2 Lena
remembers Jonas's promise, confirms the invoice arrived and reminds him about the
commute proof; on screen one receipt turns green and one stays red. The view shows
the status change only when a call reads it, never as an unexplained flash.

### Subtitles (decided by the user)

- Lena's lines are shown exactly as recorded. A wrong line means a retake.
- Jonas's lines are shown from his script (German and English), kept in a
  separate file beside the real events. Speech-recognition errors stay visible in
  the log but never change what is on screen.
- Translation of Lena's lines may run after the call; it does not have to be live.

### If time runs short (decided by the user)

Must work by Wed 9 Dec: event log, replay with audio, graph animations from tool
reads, the new call node, subtitles. Cut first: the hop strip's numbers (timings
can go on a slide), then "words light nodes". The live (non-replay) mode only
needs to be good enough for rehearsals.

## Non-goals

- The slide deck and the animated cast (next design).
- A live demo on stage; the demo is a pre-recorded video.
- Telephony/SIP, Azure Container Apps hosting, changing the voice pipeline
  (it stays Azure OpenAI Realtime speech-to-speech).
- Any form of text2cypher. New queries are fixed and parameterized like the rest.

## Anti-goals

- **Anything on screen that didn't happen in the call.** No scripted flashes, no
  invented timings. Replay re-renders real events; it never adds new ones.
- **The feed slowing down or breaking a call.** Reporting events must never add
  latency to Lena's answers, and a failing feed, view or translator must not
  affect the call. Failures are logged, not raised into the voice path.
- **Credentials in the browser.** The view gets its data from the API, never
  straight from Aura.
- Text too small to read from the back of a room.
- Any mention of the user's previous employer, in code, docs, commits or on
  screen.

## Constraints

- Talk on Tue 15 Dec 2026. The recording should happen by Thu 10 Dec, so the view
  must work end to end by Wed 9 Dec.
- Existing stack: LiveKit Agents 1.7 (Python) with Azure OpenAI Realtime
  (`gpt-realtime-mini`), FastAPI + neo4j async driver, AuraDB Professional trial
  on Azure (instance `297229d7`, ends around 21 Dec). Windows dev machine.
- LiveKit's `AgentSession` already emits the needed signals
  (`user_input_transcribed`, `conversation_item_added`,
  `function_tools_executed`, `agent_state_changed`, `metrics_collected`).
- NVL (`@neo4j-nvl/base`) can add and update nodes and relationships in place
  and move the camera (`fit` to a set of node ids). Packets travelling along
  relationships are not built in and need an overlay layer on top of NVL's node
  positions.
- Translation needs an Azure AI Translator resource. The user creates it in the
  Azure portal (free tier) and puts the key in `.env`; it is never committed.
- Video output: 1920×1080.
- Public repo: no secrets, no private project names.

## Approaches considered

**How the production is built**

- **A · One web stage with replay (chosen).** The slides and the live view are one
  web project sharing the cast, colours and animations. The feed is shown live and
  saved, so the video is made by replaying a real call. Trade-off: slides are code.
- B · Separate tools: slides in PowerPoint/Keynote, the view screen-recorded live
  and cut in an editor. Familiar, but no shared look, and every retake is a new
  call with different answers.

**How the graph looks**

- Real Aura console: the actual product and very credible, but static. It stays in
  the video as a short cut, as proof that the data is real.
- **NVL live view (chosen):** the same renderer as Aura, so it reads as Neo4j, but
  driven by the call.
- Fully custom animation: most freedom, but it no longer looks like Neo4j.

## Decided by the user

- Pre-recorded, edited demo video; epic, fun, easy to follow.
- Live view with the Neo4j look, plus a short cut to the real Aura console.
- German and English subtitles.
- The call is a story (Jonas, bathroom invoice, § 35a, commute § 9, memory call),
  not one-line commands.
- One web stage with replay.
- Storytelling across the whole talk; closing line "The agent forgets. The graph
  remembers."; the same Lena in two states (no memory, then a graph brain) in the
  slides.

## Calls made in the design (correct if wrong)

- **Dark background**, Neo4j label colours for nodes. Reads better on a projector
  and feels more like film than the light Aura theme.
- **Transport:** the agent sends its events to the API fire-and-forget; the API
  adds its own query timings and node ids, saves every event to a per-call log,
  and broadcasts them to the view over a WebSocket. One process owns the clock
  and the log.
- **Node ids in events.** API responses for the view carry the stable ids
  (`Mandant.id`, `Fall.id`, `Beleg.id`, `Paragraph.id`, `Interaction.id`) of the
  nodes each answer was built from, so the view never has to guess by name for
  tool reads. Name matching is only used for "words light nodes".
- **Initial graph** comes from a new fixed API endpoint, not from the browser.
- **Translation with Azure AI Translator:** deterministic, quick, and one more
  real Azure service in the story. It feeds only the subtitles, never the voice
  path.
- **The view lives in the repo** under `stage/` (Vite + TypeScript + NVL), so the
  deck can join it later.

- **The recording runs on Azure:** `REALTIME_PROVIDER=azure`, deployment
  `gpt-realtime-mini`. The hop strip's first hop is that deployment.
- **Lena's prompt and tool descriptions may be tuned** so each story beat really
  calls its tool (for example, § 35a goes through `paragraph_erklaeren`, not
  through what `status_abfragen` already returned). This is not a change to the
  voice pipeline. Rehearsal calls must show every beat fires before the
  recording. A beat that doesn't fire is fixed by tuning or a retake, never in
  replay.
- **The 8-second ceiling** covers the read tools. On timeout the tool returns a
  `[STEUERUNG – NICHT VORLESEN]` message and Lena phrases the apology herself;
  there is no separate speech engine for a fixed line. For `anruf_protokollieren`
  a timeout takes the existing failure branch (goodbye anyway, call still ends in
  code).
- **Subtitle timing:** in replay a line may appear from the measured start of
  its speech, even though the transcript arrived after it ended.

## Left to the builder

- How packets, pulses and ripples are drawn on the overlay, and their timing.
- How the call audio of both sides is recorded and aligned with the event clock
  (requirement: in sync within about 100 ms on replay).
- Event schema and log file format.
- How hop timings are derived from LiveKit metrics and the API's own timings,
  within the "only real measurements" rule.
- How much of the EStG network is shown at the start, as long as it stays
  readable and Jonas's neighbourhood is the focus.
- Layout settings, exact colours, fonts.
- Where the per-call logs and audio are stored (git-ignored).
