# SteuerGraph

A German voice agent that answers status calls for a tax firm from a Neo4j knowledge graph. I built it in one day at the Neo4j Mini Hack, part of Global AI Construct in Berlin (25 August 2026), a hands-on hackathon around Neo4j, GraphRAG, agentic AI and MCP. It took 3rd place out of 18 projects in the public vote ([results post](https://www.linkedin.com/feed/update/urn:li:activity:7498344697799798785/)).

All client data is invented. The legal part of the graph comes from the public XML of the Einkommensteuergesetz (EStG, the German Income Tax Act).

## The problem

Staff at tax firms keep getting interrupted by clients calling about their case: is my return done, what's still missing, when is the deadline, why does this paragraph apply to me. Each answer needs several hops: from the caller to their cases, to the documents that are in or missing, to the deadlines, and to the sections of the EStG that govern each case and what those sections cite.

Plain vector retrieval over documents flattens that into text chunks that look alike, and the path between the facts gets lost. In a graph the path is the data, so each question the agent supports is one fixed query.

## Demo

The demo is two calls (full runbook in [docs/DEMO.md](docs/DEMO.md); recording them for a talk, with the live graph view and subtitles, in [docs/STAGE.md](docs/STAGE.md)):

1. A status call. I give a client's name from the seed data, ask how my tax return is going, what's still missing and why § 35a matters for me, then say goodbye. The agent answers from the graph and, before hanging up, writes a one-line summary of the call back to the graph.
2. A memory call, in a new session that knows nothing about the first one. I ask what we talked about last time, and the agent reads back the summary it wrote a minute earlier. The memory lives in the graph, not in the session.

## How it works

```mermaid
flowchart LR
    browser(["Browser<br/>LiveKit Agents Playground"])
    terminal(["Terminal<br/>console mode"])
    lk["LiveKit Cloud"]
    agent["voice/agent.py<br/>OpenAI or Azure OpenAI Realtime<br/>5 fixed tools"]
    api["app/main.py<br/>FastAPI"]
    queries["app/queries.py<br/>4 parameterized<br/>Cypher queries"]
    db[("Neo4j AuraDB")]
    seed["seed/seed.cypher<br/>invented clients"]
    estg["ingest/parse_estg.py<br/>public EStG XML"]

    browser <-->|WebRTC audio| lk
    lk <--> agent
    terminal <-->|local audio| agent
    agent -->|HTTP| api
    api --> queries
    queries -->|async driver| db
    seed -.->|build time| db
    estg -.->|build time| db
```

The voice agent runs on LiveKit Agents with a Realtime speech-to-speech model, either OpenAI's (`gpt-realtime-2`) or the same model family deployed on Azure OpenAI in Microsoft Foundry. `REALTIME_PROVIDER` picks one; the tools, prompt and graph don't change. Its tools don't talk to Neo4j directly: they call the FastAPI app over HTTP, and all Cypher lives in `app/queries.py`. The API keeps one async Neo4j driver for the whole process; the seed and ingest scripts use the sync driver.

## Graph model

Two subgraphs, joined at `Fall`:

```mermaid
flowchart LR
    subgraph ops["Operational subgraph (seeded, invented)"]
        M["Mandant<br/>client"]
        F["Fall<br/>case"]
        B["Beleg<br/>document"]
        FR["Frist<br/>deadline"]
        I["Interaction<br/>call summary"]
    end
    subgraph law["Legal subgraph (EStG XML)"]
        P["Paragraph<br/>section of the EStG"]
    end
    M -->|HAT_FALL| F
    F -->|HAT_BELEG| B
    F -->|HAT_FRIST| FR
    M -->|CALLED| I
    F -->|GOVERNED_BY| P
    P -->|VERWEIST_AUF| P
```

| Label | Properties | Where it comes from |
|---|---|---|
| `Mandant` | `id`, `name`, `typ` | seed: 12 clients |
| `Fall` | `id`, `art`, `status` | seed: 15 cases (income tax returns, EÜR, VAT filings, one objection) |
| `Beleg` | `id`, `art`, `status` (`vorhanden` or `fehlt`) | seed: 20 documents, 8 of them missing |
| `Frist` | `id`, `art`, `datum` | seed: 5 deadlines |
| `Interaction` | `id`, `datum`, `zusammenfassung` | seed: 5 past calls; the agent adds one per call |
| `Paragraph` | `id` (`9`, `35a`, ...), `gesetz`, `titel`, `kurzname` | one node per § in the EStG XML |

- `GOVERNED_BY` is the join: the seed links cases to the sections that apply to them (14 links). It `MERGE`s the `Paragraph` nodes, so seeding and ingesting work in either order.
- `VERWEIST_AUF` is the citation network. `ingest/parse_estg.py` reads each `<norm>` whose `<enbez>` is a § number, takes its `<titel>`, and finds references in the text with the regex `§§?\s*(\d+[a-z]?)`. Self-references are dropped, and an edge is only kept if its target is a § that exists in the EStG, so references into other laws don't create phantom nodes.
- `kurzname` is a short spoken label for the 10 linked sections. The official title is missing for some of them (§§ 10, 18, 19, 21) and too long to say for others (§ 35a). The parser only writes `titel` and `gesetz`, so these labels survive a re-ingest.
- The seed is idempotent: everything is `MERGE`d on stable ids, with a uniqueness constraint on each label's `id`.

## How the voice agent stays reliable

There is no text2cypher at runtime: the model never writes a query. It picks one of five fixed tools, and what the caller says only ever reaches Cypher as a parameter (`$mandant`, `$paragraph`). Every query that runs during a call is reviewed code in `app/queries.py`. There is no vector search either.

| Tool | Calls | Used for |
|---|---|---|
| `status_abfragen(mandant)` | `GET /status/{mandant}` | full status of a client's cases |
| `fehlende_belege(mandant)` | `GET /missing/{mandant}` | "What's still missing?" |
| `paragraph_erklaeren(paragraph)` | `GET /why/{paragraph}` | why a section of the EStG applies |
| `letzte_anrufe_abfragen(mandant)` | `GET /status/{mandant}`, returns only the last calls | "What did we discuss last time?" |
| `anruf_protokollieren(mandant, zusammenfassung)` | `POST /interaction` | writes the one-line call summary before goodbye; the call ends once the goodbye has played |

The rest:

- Hanging up is code, not a model decision. Once `anruf_protokollieren` has run, the call ends as soon as the goodbye that follows it has finished playing. An earlier version gave the model an `auflegen` (hang up) tool; on `gpt-realtime-mini` the model announced the hang-up instead of calling it, so the sequencing moved into code. The model picks *what* to look up; the code decides *when* things happen.
- Failures come back as instructions, not exceptions. When the API returns 404, fails or can't be reached, the tool returns a message that starts with `[STEUERUNG – NICHT VORLESEN]` ("control, don't read aloud"). The prompt tells the model to follow it without reading it out: apologize briefly and offer a callback from a colleague.
- The prompt keeps the agent short and grounded: German only, formal "Sie", at most two short sentences and one question per reply, numbers, dates and section numbers spoken as words, never read JSON or tool names aloud, ask for the caller's name first and use it for every lookup, and answer factual questions only from the tools.
- Memory sits in the same graph as the case data. Before saying goodbye, the agent stores the call as an `Interaction` node, so one query can join a client's past calls with their cases. The model never decides what gets written where: it can only post a one-line summary, which a fixed query stores. Past calls are also part of `/status`, but they got a dedicated tool (`letzte_anrufe_abfragen`) so the model finds them when the caller asks about an earlier conversation.

## Setup and run

You need Python 3.12+, [uv](https://docs.astral.sh/uv/), a Neo4j AuraDB instance (the free tier is enough), and for the voice layer a LiveKit Cloud project and either an OpenAI API key or an Azure OpenAI Realtime deployment.

```bash
cp .env.example .env   # Aura credentials from the credentials download; LiveKit + OpenAI or Azure OpenAI keys for the voice layer
uv sync
```

Build the graph:

```bash
uv run python seed/run_seed.py        # operational subgraph, constraints, spoken labels, seeded calls
# download https://www.gesetze-im-internet.de/estg/xml.zip and unzip the BJNR*.xml to data/estg.xml
uv run python ingest/parse_estg.py    # legal subgraph (or pass the XML path as an argument)
```

Run the API:

```bash
uv run uvicorn app.main:app --reload   # http://127.0.0.1:8000, OpenAPI docs at /docs
```

Choose the speech model in `.env`:

- `REALTIME_PROVIDER=openai` (the default) uses `OPENAI_API_KEY`.
- `REALTIME_PROVIDER=azure` uses a Realtime deployment on Azure OpenAI: deploy a `gpt-realtime-*` model in Microsoft Foundry, then set `AZURE_OPENAI_ENDPOINT` (the resource endpoint, not the deployment's Target URI), `AZURE_OPENAI_API_KEY` and `AZURE_OPENAI_DEPLOYMENT`. To keep processing in the EU, use a Data Zone Standard (EU) deployment in Sweden Central or France Central; at the time of writing that offers `gpt-realtime-2.1` and `gpt-realtime-1.5`. A Global Standard deployment (which is how `gpt-realtime-2` is offered there) may process requests outside the EU. If any of them is missing the agent stops at startup and names it; it never falls back to OpenAI on its own.

The agent logs `Realtime provider: ...` at startup so you can see which one is running.

Run the voice agent (the API has to be running):

```bash
uv run python voice/agent.py console   # talk to it in the terminal, no LiveKit Cloud needed
uv run python voice/agent.py dev       # register with your LiveKit Cloud project
```

With `dev`, open the [LiveKit Agents Playground](https://agents-playground.livekit.io), select your project, connect and speak German. The worker has no agent name, so it joins every new room in the project: use a project just for this. Set `STEUER_GRAPH_API` if the API isn't on `http://127.0.0.1:8000`.

On Windows, `.\demo.ps1` starts the API in a second PowerShell window and the agent in `dev` mode; `.\demo.ps1 console` uses the terminal loop instead.

Other scripts:

```bash
uv run pytest                          # offline API contract tests, plus live tests against Aura (skipped while it is paused; they delete what they create)
uv run python scripts/reset_demo.py    # delete agent-written calls, keep the 5 seeded ones
```

## Endpoints

| Method | Path | Returns |
|---|---|---|
| `GET` | `/status/{mandant}` | the client, their cases with documents, deadlines and governing sections, and the last three calls. |
| `GET` | `/missing/{mandant}` | missing documents per case, with that case's deadlines. An empty list if nothing is missing. |
| `GET` | `/why/{paragraph}` | a section's title and spoken label, the sections it cites and is cited by, and the cases it governs. Takes `35a`, `§ 35a` or `35 a`. 404 if it's not in the graph. |
| `POST` | `/interaction` | stores `{"mandant", "zusammenfassung"}` as an `Interaction` node with a `CALLED` edge. 201 with both ids. |
| `GET` | `/health` | 200 when Neo4j answers, 503 when it doesn't. |

`{mandant}` is a client id (`M002`) or the name as the agent heard it, ignoring case and umlaut spelling (`Brückner`, `Bruckner` and `Brueckner` all match). One rule picks the client for every route ([app/mandant.py](app/mandant.py)): an exact id wins, then an exact name, then a partial name if only one client fits. No match is a 404. A name that fits several clients is a 409, and Lena asks for the full name without naming anyone else. A name under two characters is a 422. If Neo4j can't be reached, every route answers 503 with `Retry-After`.

The response models in [app/models.py](app/models.py) are the contract with the agent, and OpenAPI docs are at `/docs`. The stage's routes (`/events`, `/ws`, `/graph`, `/calls/...`) are described in [docs/STAGE.md](docs/STAGE.md). Set `STAGE_FEED=0` to leave them out. Request bodies over 1 MB get a 413.

For example, from the seed data:

```bash
curl http://127.0.0.1:8000/missing/M002
```

```json
{
  "mandant": "M002",
  "offene_punkte": [
    {
      "name": "Jonas Brückner",
      "fall": "F002",
      "fall_art": "ESt-Erklärung 2025",
      "fehlende_belege": ["Handwerkerrechnung", "Nachweis Fahrtkosten"],
      "fristen": [
        {"art": "Abgabefrist ESt 2025", "datum": "2027-03-01"},
        {"art": "Belege an Kanzlei", "datum": "2027-01-15"}
      ]
    }
  ]
}
```

## Security

The API has no authentication, on purpose. It binds to 127.0.0.1, and its only clients, the voice agent and the stage, run on the same machine. A key would stop no one that the loopback address doesn't already stop. Two things change that:

- **The API leaves the machine.** Before deploying it (for example to Azure Container Apps), set `STAGE_FEED=0` and give the API internal ingress, so only the agent can reach it. If it must be public, require a shared key from Key Vault and compare it with `secrets.compare_digest`.
- **Real callers.** The bigger gap is the caller, not the API: Lena reads a case to anyone who says a client's name. A tax firm would verify the caller first, for example by calling back the stored number or asking for a PIN.

What the API already does: user input reaches Neo4j only as query parameters, the agent escapes every tool argument as a single URL segment, the stage's WebSocket accepts only local pages, and request bodies are capped at 1 MB.

## Queries to try in the Neo4j console

The most-cited sections of the EStG. On the version I loaded in August 2026, § 52 (Anwendungsvorschriften, the application rules) led with 134 incoming references:

```cypher
MATCH (p:Paragraph)<-[:VERWEIST_AUF]-(citing)
WITH p, count(citing) AS zitiert_von ORDER BY zitiert_von DESC LIMIT 10
RETURN p.id AS par, coalesce(p.kurzname, p.titel) AS thema, zitiert_von
```

Both subgraphs in one picture: call memory, client, case, law:

```cypher
MATCH p = (:Interaction)<-[:CALLED]-(:Mandant)-[:HAT_FALL]->(:Fall)-[:GOVERNED_BY]->(:Paragraph)
RETURN p LIMIT 50
```

The operational subgraph on its own:

```cypher
MATCH p = (:Mandant)-[:HAT_FALL]->(:Fall)-[:HAT_BELEG]->(:Beleg)
RETURN p LIMIT 50
```

The neighborhood of § 9 (Werbungskosten) in the citation network:

```cypher
MATCH p = (:Paragraph {id:'9'})-[:VERWEIST_AUF]-()
RETURN p
```

The calls one client has had, newest first, including the ones the agent wrote:

```cypher
MATCH (m:Mandant {id:'M002'})-[:CALLED]->(i:Interaction)
RETURN i.datum, i.zusammenfassung ORDER BY i.datum DESC
```

## What I'd build next

- Real caller identification. The agent asks for a name, and the API reads and writes only when that name fits exactly one client. On a phone line I'd identify the caller from their number plus a second factor before reading anything.
- Phone calls instead of the browser, with Twilio SIP into LiveKit.
- A cascaded German pipeline (Deepgram speech-to-text, an LLM, ElevenLabs text-to-speech) instead of speech to speech, for more control over German recognition and pronunciation. The design doc keeps this as the upgrade path.
- Better citation parsing. The regex only takes the first number after "§§", can't tell an EStG reference from a reference into another law that uses the same number, and works on whole sections, not on individual Absätze.
- Run the live tests against Neo4j in Docker, so they don't depend on a cloud instance. The API's contract tests already run without a database.

## Repository layout

```
app/        FastAPI app: voice and stage routes, the client-matching rule (mandant.py), models, and every Cypher query (queries.py)
voice/      LiveKit voice agent
seed/       seed.cypher and the script that runs it
ingest/     EStG XML parser for the legal subgraph
scripts/    reset_demo.py
tests/      offline contract tests, plus live tests marked `aura`
docs/       demo runbook, voice-layer design spec and implementation plan
```

`.mcp.json` and `.vscode/mcp.json` connect the editor to the Aura MCP server and the GraphAcademy MCP server. I only used the Aura MCP server while building, to seed, inspect and check the graph from my AI pair-programmer; it's not in the runtime path.

`.agents/` and `.claude/` hold Neo4j agent skills vendored from the workshop starter (from `neo4j-contrib/neo4j-skills`, pinned in `skills-lock.json`); they're not part of the app.
