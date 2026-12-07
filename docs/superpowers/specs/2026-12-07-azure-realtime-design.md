# Azure OpenAI Realtime for the voice agent — design

## Intent

SteuerGraph will be presented at an Azure community meetup (Berlin, 15 Dec 2026).
Today the voice agent calls OpenAI's Realtime API directly. This change lets the
same agent run its speech-to-speech model on Azure OpenAI (Microsoft Foundry),
without touching the graph, the API or the tools — which is itself the talk's
point: the model is swappable, the graph layer is not affected.

## Goals

- `voice/agent.py` can use Azure OpenAI Realtime or OpenAI Realtime, chosen by
  one env var, `REALTIME_PROVIDER` (`openai` | `azure`).
- Default stays `openai`, so nothing changes until an Azure deployment is verified.
- Misconfiguration fails at startup with a clear message naming the missing
  variable, never mid-call.
- The worker logs which provider and deployment it runs on.

## Non-goals

- Hosting on Azure (Container Apps, managed identity / keyless auth). That is a
  later, separate step; this design only keeps the door open.
- Changing the prompt, tools, voice, API or Cypher.

## Anti-goals

- Secrets in code or in committed files. Keys live only in the gitignored `.env`.
- A silent fallback from Azure to OpenAI: if `azure` is selected and broken,
  the worker must stop with an error, so a recording never runs on the wrong
  provider by accident.

## Approaches

1. **Env-switchable provider** — chosen. One small function picks
   `RealtimeModel(...)` or `RealtimeModel.with_azure(...)`. Keeps OpenAI
   working while the Azure free-trial credits (30 days) and quota are uncertain.
2. Azure only — simpler, but development would depend on a trial subscription.
3. Also move hosting to Azure Container Apps now — more Azure, more moving parts
   in 8 days; deferred until the demo is recorded.

## Design

- `build_realtime_model(env)` in `voice/agent.py`, taking a mapping (defaults to
  `os.environ`) so it is unit-testable without network:
  - `openai`: `openai.realtime.RealtimeModel(model="gpt-realtime-2", voice="marin")` (unchanged).
  - `azure`: `openai.realtime.RealtimeModel.with_azure(azure_deployment=…,
    azure_endpoint=…, api_key=…, voice="marin")` from `AZURE_OPENAI_DEPLOYMENT`,
    `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`. All three required.
  - anything else: `ValueError` naming the allowed values.
- The worker calls it once at startup (prewarm/entrypoint), logs
  `provider=… deployment=…`.
- `.env.example`, README and `docs/DEMO.md` document the four new keys and how
  to switch.
- Tests in `tests/test_realtime_provider.py` stub `RealtimeModel` /
  `with_azure` and assert which constructor gets which arguments, plus the
  error cases. No live Aura or Azure needed.

## Left to the builder

- Exact log wording; where in the worker lifecycle the check runs, as long as
  it is before the first call.
- Whether `marin` exists on the Azure deployment is verified in the first
  Azure test call; if not, pick the closest Azure voice and note it.
