# Azure OpenAI Realtime provider switch — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let `voice/agent.py` run its Realtime model on Azure OpenAI or OpenAI, chosen by `REALTIME_PROVIDER`.

**Architecture:** One pure function, `build_realtime_model(env)`, picks the constructor from a mapping of env vars; `__main__` calls it once before `run_app` so misconfiguration stops the worker before it registers, and `entrypoint` calls it per job.

**Tech Stack:** Python 3.12, LiveKit Agents 1.7 (`livekit-plugins-openai` 1.7.0, `RealtimeModel.with_azure`), pytest.

**Spec:** `docs/superpowers/specs/2026-12-07-azure-realtime-design.md`

## Global Constraints

- `REALTIME_PROVIDER` values: `openai` | `azure`; unset means `openai`.
- OpenAI path unchanged: `model="gpt-realtime-2"`, `voice="marin"`.
- Azure path needs `AZURE_OPENAI_DEPLOYMENT`, `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`; voice `marin`.
- No silent fallback from `azure` to `openai`. No secrets in committed files.
- No references to private projects in the public repo.

## Review Focus

1. `REALTIME_PROVIDER="Azure "` (case/whitespace from hand-edited `.env`) → treated as `azure`.
2. `AZURE_OPENAI_API_KEY=` present but empty → reported as missing, like an absent key.
3. Several Azure vars missing → one error naming all of them, not one per restart.
4. Bad config in `dev` mode → error before the worker registers with LiveKit, not when the first call arrives.
5. Running with `openai` while Azure vars are set → still OpenAI; Azure vars ignored.

Tests for 1, 2, 3 and 5 are in Task 1; 4 is covered by calling the builder in `__main__` (Task 1, Step 3) and checked manually in Task 2.

---

### Task 1: `build_realtime_model` with tests, wired into the worker

**Files:**
- Modify: `voice/agent.py` (entrypoint, `__main__`)
- Test: `tests/test_realtime_provider.py`

**Interfaces:**
- Produces: `build_realtime_model(env: Mapping[str, str] | None = None) -> openai.realtime.RealtimeModel` (None → `os.environ`); raises `ValueError` on unknown provider or missing Azure vars. `describe_provider(env) -> str` returning e.g. `"azure (deployment gpt-realtime-2)"` / `"openai (gpt-realtime-2)"` for the startup log.

- [ ] **Step 1: Write the failing tests** — monkeypatch `voice.agent.openai.realtime.RealtimeModel` with a stub class whose `__init__` and classmethod `with_azure` record kwargs.

```python
AZ = {"REALTIME_PROVIDER": "azure", "AZURE_OPENAI_DEPLOYMENT": "dep",
      "AZURE_OPENAI_ENDPOINT": "https://x.openai.azure.com", "AZURE_OPENAI_API_KEY": "k"}

def test_default_is_openai(stub): build_realtime_model({}); assert stub.calls == [("init", {"model": "gpt-realtime-2", "voice": "marin"})]
def test_openai_ignores_azure_vars(stub): build_realtime_model({**AZ, "REALTIME_PROVIDER": "openai"}); assert stub.calls[0][0] == "init"
def test_azure(stub): build_realtime_model(AZ); assert stub.calls == [("with_azure", {"azure_deployment": "dep", "azure_endpoint": "https://x.openai.azure.com", "api_key": "k", "voice": "marin"})]
def test_provider_normalized(stub): build_realtime_model({**AZ, "REALTIME_PROVIDER": " Azure "}); assert stub.calls[0][0] == "with_azure"
def test_missing_and_empty_azure_vars_named_together(stub):
    with pytest.raises(ValueError, match="AZURE_OPENAI_ENDPOINT.*AZURE_OPENAI_API_KEY"):
        build_realtime_model({"REALTIME_PROVIDER": "azure", "AZURE_OPENAI_DEPLOYMENT": "dep", "AZURE_OPENAI_API_KEY": ""})
def test_unknown_provider(stub):
    with pytest.raises(ValueError, match="openai.*azure"): build_realtime_model({"REALTIME_PROVIDER": "gemini"})
```

- [ ] **Step 2: Run** `uv run pytest tests/test_realtime_provider.py -v` — Expected: FAIL (ImportError, `build_realtime_model` not defined).

- [ ] **Step 3: Implement** `build_realtime_model` and `describe_provider` in `voice/agent.py`; `entrypoint` uses `llm=build_realtime_model()`; `__main__` calls `build_realtime_model()` and logs `describe_provider(os.environ)` before `run_app`.

- [ ] **Step 4: Run** `uv run pytest tests/test_realtime_provider.py -v` — Expected: 6 passed. Also `uv run python -c "import voice.agent"` imports cleanly.

- [ ] **Step 5: Commit** `feat: switchable Realtime provider (OpenAI or Azure OpenAI)`.

### Task 2: Docs and manual check

**Files:**
- Modify: `.env.example`, `README.md` (setup + "How it works"), `docs/DEMO.md` (pre-flight)

- [ ] **Step 1:** `.env.example`: add `REALTIME_PROVIDER=openai` and the three `AZURE_OPENAI_*` keys with a one-line comment each (endpoint format `https://<resource>.openai.azure.com`, deployment = the name chosen in Foundry).
- [ ] **Step 2:** README: one short paragraph on choosing the provider; mention Azure in the architecture text. DEMO.md pre-flight: check the startup log line shows the intended provider.
- [ ] **Step 3: Manual check:** `$env:REALTIME_PROVIDER="azure"; uv run python voice/agent.py dev` with no Azure vars → exits with the ValueError naming all three vars, no "registered worker" line.
- [ ] **Step 4: Commit** `docs: Azure OpenAI Realtime setup and provider switch`.
