"""steuer-graph voice agent — LiveKit + a Realtime speech model (OpenAI or Azure OpenAI).

Terminal dev loop (mic in the terminal, no LiveKit Cloud needed):
  uv run python voice/agent.py console
Register with the LiveKit Cloud project for the browser demo:
  uv run python voice/agent.py dev
"""

import asyncio
import json
import os
import sys
import time
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from urllib.parse import quote, urlsplit

import httpx
from dotenv import load_dotenv
from livekit import agents
from livekit.agents import Agent, AgentSession, RunContext, function_tool, get_job_context
from livekit.plugins import openai
from openai.types.realtime import AudioTranscription
from openai.types.realtime.realtime_audio_input_turn_detection import SemanticVad

# Run as `python voice/agent.py`, Python puts voice/ on the path, not the repo root.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from voice.feed import Reporter, attach, make_call_id, save_recording  # noqa: E402

load_dotenv()

API_BASE = os.environ.get("STEUER_GRAPH_API", "http://127.0.0.1:8000")
# Shared with the API (same machine): each call's events, audio and subtitles.
RECORDINGS_DIR = Path(os.environ.get("RECORDINGS_DIR", "recordings"))

OPENAI_MODEL = "gpt-realtime-2"
VOICE = "marin"
AZURE_VARS = ("AZURE_OPENAI_DEPLOYMENT", "AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_API_KEY")

# Callers speak German, so tell the transcriber; otherwise short phrases come
# back as French or Persian. whisper-1 is what Azure Realtime serves without an
# extra deployment.
TRANSCRIBER = {"openai": "gpt-4o-mini-transcribe", "azure": "whisper-1"}
# Semantic VAD waits for a meaningful utterance, so "Mmm" or speaker echo does
# not cut Lena off. (The plugin's Azure default is server_vad with 200 ms of
# silence, which interrupted almost every answer.)
TURN_DETECTION = SemanticVad(type="semantic_vad", eagerness="low", create_response=True, interrupt_response=True)


def _audio_input(provider: str) -> dict:
    return {
        "input_audio_transcription": AudioTranscription(model=TRANSCRIBER[provider], language="de"),
        "turn_detection": TURN_DETECTION,
    }


def _provider(env: Mapping[str, str]) -> str:
    provider = (env.get("REALTIME_PROVIDER") or "openai").strip().lower()
    if provider not in ("openai", "azure"):
        raise ValueError(f"REALTIME_PROVIDER must be 'openai' or 'azure', got {provider!r}")
    return provider


def _check_azure_endpoint(endpoint: str) -> None:
    """The plugin appends /openai/... itself, so only a bare https resource URL works.

    Catches the .env.example placeholder and the Target URI / v1 URL that the
    Foundry deployment page shows, which would otherwise fail on the first call.
    """
    url = urlsplit(endpoint)
    host = url.hostname or ""
    if url.scheme != "https" or not host or "<" in endpoint or url.path not in ("", "/") or url.query:
        raise ValueError(
            "AZURE_OPENAI_ENDPOINT must be the resource endpoint from 'Keys and Endpoint', "
            f"like https://<resource>.openai.azure.com — not a Target URI; got {endpoint!r}"
        )


def build_realtime_model(env: Mapping[str, str] | None = None) -> openai.realtime.RealtimeModel:
    """Speech-to-speech model from REALTIME_PROVIDER: OpenAI (default) or Azure OpenAI.

    Azure never falls back to OpenAI: missing settings stop the worker instead.
    """
    env = os.environ if env is None else env
    if _provider(env) == "openai":
        api_key = env.get("OPENAI_API_KEY", "").strip()
        if not api_key:
            raise ValueError("REALTIME_PROVIDER=openai needs OPENAI_API_KEY in .env")
        return openai.realtime.RealtimeModel(model=OPENAI_MODEL, voice=VOICE, api_key=api_key, **_audio_input("openai"))
    missing = [name for name in AZURE_VARS if not env.get(name, "").strip()]
    if missing:
        raise ValueError(f"REALTIME_PROVIDER=azure needs {', '.join(missing)} in .env")
    _check_azure_endpoint(env["AZURE_OPENAI_ENDPOINT"].strip())
    return openai.realtime.RealtimeModel.with_azure(
        azure_deployment=env["AZURE_OPENAI_DEPLOYMENT"].strip(),
        azure_endpoint=env["AZURE_OPENAI_ENDPOINT"].strip(),
        api_key=env["AZURE_OPENAI_API_KEY"].strip(),
        voice=VOICE,
        **_audio_input("azure"),
    )


def describe_provider(env: Mapping[str, str] | None = None) -> str:
    """One line for the startup log, e.g. 'azure (deployment gpt-realtime-2)'."""
    env = os.environ if env is None else env
    if _provider(env) == "azure":
        return f"azure (deployment {env.get('AZURE_OPENAI_DEPLOYMENT', '').strip()})"
    return f"openai ({OPENAI_MODEL})"


def startup_check(env: Mapping[str, str] | None = None) -> str:
    """Validate the provider config before the worker registers; return the line to show.

    Leaves logging alone: LiveKit's CLI installs its own root handler, and a
    second one would print every log line twice.
    """
    build_realtime_model(env)
    return f"Realtime provider: {describe_provider(env)}"

# Control token pattern: a tool result the LLM must act on
# but never read aloud.
FEHLER = (
    "[STEUERUNG – NICHT VORLESEN] Datensatz nicht gefunden oder System nicht "
    "erreichbar. Entschuldige dich kurz und biete einen Rückruf durch eine "
    "Kollegin an."
)

# The API answers 409 when a name fits several clients and 422 when it is too
# short to mean anyone. Lena then asks again, and never offers other names.
UNKLAR = (
    "[STEUERUNG – NICHT VORLESEN] Der Name passt nicht eindeutig zu einem "
    "Mandanten. Bitte den Anrufer freundlich um seinen vollständigen Namen und "
    "nenne keine anderen Mandanten."
)

# The API answers 404 when no client has this name. That is no outage: the
# model most likely misheard the name (in one test call it turned "Brückner"
# into "Bögner"). Spelled letters survive the audio far better than the name.
UNBEKANNT = (
    "[STEUERUNG – NICHT VORLESEN] Unter diesem Namen ist kein Mandant zu finden; "
    "vermutlich wurde der Name falsch verstanden. Bitte den Anrufer freundlich, "
    "seinen Nachnamen zu buchstabieren, und frage dann mit dem buchstabierten "
    "Namen erneut ab. Nenne keine anderen Mandanten."
)

INSTRUCTIONS = """\
Du bist Lena, die freundliche Telefonassistentin einer Steuerkanzlei.
Stimme: ruhig, warm und professionell, im ganzen Gespräch gleichbleibend – dieselbe Tonhöhe, dasselbe mittlere Tempo, dieselbe Lautstärke.
Wechsle nie Stimme, Tonlage oder Sprechstil, auch nicht nach einem Werkzeugergebnis, bei Fachbegriffen oder bei der Verabschiedung.
Sprich ausschließlich Deutsch und verwende die Sie-Form.
Antworte in höchstens zwei kurzen Sätzen und stelle höchstens eine Frage pro Antwort.
Sprich Zahlen, Daten und Paragraphen als Wörter (zum Beispiel: "Paragraph neun EStG, Werbungskosten").
Lies niemals JSON, Werkzeugnamen oder rohe Werkzeugausgaben vor — fasse sie natürlich zusammen.
Frage zu Beginn nach dem Namen des Anrufers und verwende diesen Namen für alle Abfragen.
Nach status_abfragen sprich den Anrufer mit dem Namen aus dem Ergebnis an, in dessen Schreibweise, nicht mit dem gehörten Namen.
Beantworte Fachfragen nur mit Hilfe deiner Werkzeuge; erfinde keine Informationen.
Liefert ein Werkzeug eine Meldung, die mit [STEUERUNG] beginnt, befolge sie, ohne sie vorzulesen.
Du hast über den Graphen Zugriff auf frühere Anrufe dieses Mandanten: Bei Fragen wie "Was hatten wir zuletzt besprochen?" rufe letzte_anrufe_abfragen auf. Behaupte niemals, du hättest kein Gedächtnis.
Fragt der Anrufer, ob sich etwas steuerlich lohnt, ob etwas zählt oder absetzbar ist oder was ein Paragraph bringt, rufe paragraph_erklaeren auf – auch wenn der Paragraph schon im Status stand.
Fragt der Anrufer nach seinem Stand, ob Unterlagen angekommen sind oder was noch fehlt, rufe status_abfragen auf und gleiche das Ergebnis mit dem ab, was er beim letzten Anruf angekündigt hat.
Nennt der Status eine Kanzlei-Frist und eine gesetzliche Abgabefrist, nenne beide, auch wenn der Anrufer nur nach einer fragt.
Bevor du dich verabschiedest, rufe das Werkzeug anruf_protokollieren mit einer einzeiligen deutschen Zusammenfassung des Gesprächs auf.
Nach anruf_protokollieren: verabschiede dich in einem kurzen Satz. Das Gespräch endet danach automatisch; kündige das Beenden nicht an.
"""


# A caller waits at most this long for any tool; then Lena apologizes instead
# of leaving silence on the line.
TOOL_TIMEOUT_S = 8.0

ZEITLIMIT = (
    "[STEUERUNG – NICHT VORLESEN] Die Abfrage dauert gerade zu lange. "
    "Entschuldige dich kurz, sag, dass das System gerade langsam ist, und biete "
    "einen Rückruf durch eine Kollegin an."
)


@dataclass
class CallState:
    """Per-call data the tools read from RunContext.userdata."""

    call_id: str | None = None
    reporter: Reporter | None = None
    # One HTTP client for the whole call, built off the event loop (see _http).
    http: "asyncio.Future[httpx.AsyncClient] | None" = None
    # The client's name as the graph spells it, once a lookup matched. Later
    # tools send this instead of what the model heard: a misheard name must not
    # break a call that already found its client.
    mandant: str | None = None


def _mandant(context: RunContext, heard: str) -> str:
    """The name to send: the matched client's, else the one the model heard."""
    return getattr(context.userdata, "mandant", None) or heard


def _remember(context: RunContext, raw: str) -> None:
    """Keep the graph's spelling of the client from a successful lookup."""
    try:
        name = json.loads(raw).get("name")
    except (json.JSONDecodeError, AttributeError):
        return
    if isinstance(name, str) and name:
        context.userdata.mandant = name


async def _http(state: CallState) -> httpx.AsyncClient:
    """The call's HTTP client. Building one costs ~300 ms of synchronous SSL setup,
    so it happens once per call, in a worker thread, never on the audio loop."""
    if state.http is None:
        state.http = asyncio.ensure_future(asyncio.to_thread(httpx.AsyncClient, timeout=TOOL_TIMEOUT_S))
    # shield: a tool that hits its time limit must not cancel the shared client build
    return await asyncio.shield(state.http)


async def close_http(state: CallState) -> None:
    if state.http is not None and state.http.done() and not state.http.cancelled() and state.http.exception() is None:
        await state.http.result().aclose()
    state.http = None


async def _api(
    context: RunContext, tool: str, args: dict, method: str, path: str, json: dict | None = None
) -> httpx.Response:
    """The one way tools reach the API: whole request under TOOL_TIMEOUT_S.

    Sends X-Call-Id so the API can file its query events under this call.
    Raises TimeoutError or httpx.HTTPError; callers turn those into control text.
    """
    state = context.userdata
    call_id = getattr(state, "call_id", None)
    reporter = getattr(state, "reporter", None)
    headers = {"X-Call-Id": call_id} if call_id else None

    async def request() -> httpx.Response:
        client = await _http(state)
        if method == "GET":
            return await client.get(f"{API_BASE}{path}", headers=headers)
        return await client.post(f"{API_BASE}{path}", json=json, headers=headers)

    if reporter:
        reporter.emit("tool_started", tool=tool, args=args)
    t0 = time.monotonic()
    outcome = "error"
    try:
        resp = await asyncio.wait_for(request(), TOOL_TIMEOUT_S)
        outcome = "ok" if resp.status_code < 400 else "not_found" if resp.status_code == 404 else "error"
        return resp
    except TimeoutError:
        outcome = "timeout"
        raise
    finally:
        if reporter:
            reporter.emit("tool_done", tool=tool, ms=round((time.monotonic() - t0) * 1000), outcome=outcome)


def _segment(value: str) -> str:
    """One URL path segment from a model-chosen argument.

    The model fills tool arguments from what the caller says, so a value like
    "../calls/<id>/events" must not climb out of the tool's route: httpx would
    collapse the dot segments and reach another call's transcript. Every reserved
    character is escaped, and so are the dots of a bare "." or "..", which quote() keeps.
    """
    seg = quote(value, safe="")
    return seg.replace(".", "%2E") if seg in (".", "..") else seg


async def _get(
    context: RunContext, tool: str, args: dict, path: str, unklar: str = UNKLAR, unbekannt: str = UNBEKANNT
) -> str:
    """GET a route; turn refusals into control text.

    `unbekannt` answers 404 (no client by this name), `unklar` 409/422 (an unclear name).
    """
    try:
        resp = await _api(context, tool, args, "GET", path)
        if resp.status_code == 404:
            return unbekannt
        if resp.status_code in (409, 422):
            return unklar
        resp.raise_for_status()
        return resp.text
    except TimeoutError:
        return ZEITLIMIT
    except httpx.HTTPError:
        return FEHLER


@function_tool()
async def status_abfragen(context: RunContext, mandant: str) -> str:
    """Liefert den vollständigen Fallstatus eines Mandanten: Fälle, Belege, Fristen, relevante EStG-Paragraphen und die letzten Anrufe. `mandant` ist der Name oder die Mandanten-ID, wie der Anrufer sich vorgestellt hat."""
    mandant = _mandant(context, mandant)
    raw = await _get(context, "status_abfragen", {"mandant": mandant}, f"/status/{_segment(mandant)}")
    if not raw.startswith("[STEUERUNG"):
        _remember(context, raw)
    return raw


@function_tool()
async def fehlende_belege(context: RunContext, mandant: str) -> str:
    """Liefert nur die noch fehlenden Belege eines Mandanten samt zugehöriger Fristen. Für die Frage "Was fehlt noch?"."""
    mandant = _mandant(context, mandant)
    return await _get(context, "fehlende_belege", {"mandant": mandant}, f"/missing/{_segment(mandant)}")


@function_tool()
async def paragraph_erklaeren(context: RunContext, paragraph: str) -> str:
    """Liefert Kontext zu einem EStG-Paragraphen: Thema, Zitierbeziehungen und betroffene Fälle. `paragraph` ist die Nummer, zum Beispiel "9" oder "35a"."""
    return await _get(context, "paragraph_erklaeren", {"paragraph": paragraph}, f"/why/{_segment(paragraph)}", unklar=FEHLER, unbekannt=FEHLER)


@function_tool()
async def letzte_anrufe_abfragen(context: RunContext, mandant: str) -> str:
    """Liefert die Zusammenfassungen der letzten Anrufe dieses Mandanten bei der Kanzlei, neueste zuerst. Nutze dieses Werkzeug bei Fragen zu früheren Gesprächen, zum Beispiel "Was hatten wir beim letzten Anruf besprochen?"."""
    mandant = _mandant(context, mandant)
    raw = await _get(context, "letzte_anrufe_abfragen", {"mandant": mandant}, f"/status/{_segment(mandant)}")
    if raw.startswith("[STEUERUNG"):
        return raw
    _remember(context, raw)
    try:
        anrufe = json.loads(raw).get("letzte_anrufe") or []
    except json.JSONDecodeError:
        return FEHLER
    if not anrufe:
        return "[STEUERUNG – NICHT VORLESEN] Für diesen Mandanten sind keine früheren Anrufe verzeichnet."
    return json.dumps(anrufe, ensure_ascii=False)


@function_tool()
async def anruf_protokollieren(context: RunContext, mandant: str, zusammenfassung: str) -> str:
    """Speichert am Gesprächsende eine einzeilige deutsche Zusammenfassung dieses Anrufs für den Mandanten. Vor der Verabschiedung genau einmal aufrufen."""
    body = {"mandant": _mandant(context, mandant), "zusammenfassung": zusammenfassung}
    try:
        resp = await _api(context, "anruf_protokollieren", body, "POST", "/interaction", json=body)
        if resp.status_code == 404:
            # Nothing is saved yet: keep the line open so Lena can ask and log again.
            return UNBEKANNT
        resp.raise_for_status()
        antwort = "[STEUERUNG – NICHT VORLESEN] Zusammenfassung gespeichert. Verabschiede dich freundlich."
    except (TimeoutError, httpx.HTTPError):
        antwort = "[STEUERUNG – NICHT VORLESEN] Speichern fehlgeschlagen; trotzdem freundlich verabschieden."
    _auflegen_nach_dieser_antwort(context)
    return antwort


def _auflegen_nach_dieser_antwort(context: RunContext) -> None:
    """End the call in code once this turn — the goodbye that follows this tool — has played.

    The model only has to say goodbye. Leaving the hang-up to a tool call failed
    with gpt-realtime-mini, which announced the hang-up instead of calling it.
    """
    context.speech_handle.add_done_callback(lambda _: get_job_context().shutdown(reason="Gespräch beendet"))


TOOLS = [status_abfragen, fehlende_belege, paragraph_erklaeren, letzte_anrufe_abfragen, anruf_protokollieren]


server = agents.AgentServer()


async def on_session_end(ctx: agents.JobContext) -> None:
    """Keep the call recording next to its event log, then flush the feed."""
    state: CallState | None = ctx.proc.userdata.get("call")
    if not state or not state.call_id:
        return
    try:
        save_recording(ctx.make_session_report(), RECORDINGS_DIR / state.call_id)
    except Exception:  # noqa: BLE001 — never fail the job over the recording
        print(f"Could not save the recording for {state.call_id}", file=sys.stderr)
    await close_http(state)
    if state.reporter:
        await state.reporter.aclose()


# No agent_name: automatic dispatch — the agent joins every new room in the
# (dedicated, demo-only) LiveKit project. Keeps the hosted Agents Playground
# working without a dispatch rule.
@server.rtc_session(on_session_end=on_session_end)
async def entrypoint(ctx: agents.JobContext) -> None:
    await ctx.connect()
    call_id = make_call_id(ctx.room.name, datetime.now())
    state = CallState(call_id=call_id, reporter=Reporter(call_id, API_BASE))
    ctx.proc.userdata["call"] = state
    state.reporter.emit("call_started", provider=describe_provider())
    session = AgentSession(
        llm=build_realtime_model(),
        userdata=state,
    )
    attach(session, state.reporter)
    await session.start(
        room=ctx.room,
        agent=Agent(
            instructions=INSTRUCTIONS,
            tools=TOOLS,
        ),
        # Keep the call audio (both sides, stereo) for the replay; nothing else.
        record={"audio": True, "traces": False, "logs": False, "transcript": False},
    )
    await session.generate_reply(
        instructions="Begrüße den Anrufer auf Deutsch als Assistentin der Kanzlei und frage nach dem Namen."
    )


if __name__ == "__main__":
    # Fail on a bad provider config here, before the worker registers,
    # not when the first call arrives.
    print(startup_check(), file=sys.stderr)
    agents.cli.run_app(server)
