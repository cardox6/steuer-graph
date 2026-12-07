"""REALTIME_PROVIDER picks OpenAI or Azure OpenAI for the voice agent (no network)."""

import logging

import pytest

from voice import agent
from voice.agent import build_realtime_model

AZ = {
    "REALTIME_PROVIDER": "azure",
    "AZURE_OPENAI_DEPLOYMENT": "dep",
    "AZURE_OPENAI_ENDPOINT": "https://x.openai.azure.com",
    "AZURE_OPENAI_API_KEY": "k",
}


@pytest.fixture()
def stub(monkeypatch):
    """Replace RealtimeModel with a recorder of which constructor got which kwargs."""
    calls = []

    class StubModel:
        def __init__(self, **kwargs):
            calls.append(("init", kwargs))

        @classmethod
        def with_azure(cls, **kwargs):
            calls.append(("with_azure", kwargs))
            return cls.__new__(cls)

    monkeypatch.setattr(agent.openai.realtime, "RealtimeModel", StubModel)
    StubModel.calls = calls
    return StubModel


OA = {"OPENAI_API_KEY": "sk"}
OA_CALL = ("init", {"model": "gpt-realtime-2", "voice": "marin", "api_key": "sk"})
CORE = {"model", "voice", "api_key", "azure_deployment", "azure_endpoint"}


def core(stub):
    """Connection kwargs only; audio-input settings are asserted separately."""
    return [(kind, {k: v for k, v in kw.items() if k in CORE}) for kind, kw in stub.calls]


@pytest.mark.parametrize(
    ("env", "transcriber"),
    [(OA, "gpt-4o-mini-transcribe"), (AZ, "whisper-1")],
)
def test_input_audio_is_german_with_calm_turn_detection(stub, env, transcriber):
    # Untuned Azure defaults (server_vad, 200 ms silence, no language) produced
    # French/Persian transcripts and let "Mmm" cut Lena off mid-sentence.
    build_realtime_model(env)
    kw = stub.calls[0][1]
    assert kw["input_audio_transcription"].model == transcriber
    assert kw["input_audio_transcription"].language == "de"
    td = kw["turn_detection"]
    assert (td.type, td.eagerness, td.create_response, td.interrupt_response) == ("semantic_vad", "low", True, True)


def test_default_is_openai(stub):
    build_realtime_model(OA)
    assert core(stub) == [OA_CALL]


def test_openai_ignores_azure_vars(stub):
    build_realtime_model({**AZ, **OA, "REALTIME_PROVIDER": "openai"})
    assert core(stub) == [OA_CALL]


def test_openai_needs_nonempty_key(stub):
    # .env.example ships OPENAI_API_KEY= empty; dotenv turns that into "".
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        build_realtime_model({"OPENAI_API_KEY": ""})
    assert stub.calls == []


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://<resource>.openai.azure.com",  # .env.example placeholder left in
        "https://x.openai.azure.com/openai/realtime?api-version=2025-04-01-preview&deployment=dep",  # Target URI
        "https://x.openai.azure.com/openai/v1/",  # v1 base URL
        "http://x.openai.azure.com",
    ],
)
def test_azure_rejects_wrong_endpoint_shapes(stub, endpoint):
    with pytest.raises(ValueError, match="AZURE_OPENAI_ENDPOINT"):
        build_realtime_model({**AZ, "AZURE_OPENAI_ENDPOINT": endpoint})
    assert stub.calls == []


@pytest.mark.parametrize(
    "endpoint",
    ["https://x.openai.azure.com/", "https://x.cognitiveservices.azure.com", "https://x.services.ai.azure.com"],
)
def test_azure_accepts_resource_endpoints(stub, endpoint):
    build_realtime_model({**AZ, "AZURE_OPENAI_ENDPOINT": endpoint})
    assert stub.calls[0][0] == "with_azure"


def test_startup_check_reports_provider_without_touching_root_logging(stub):
    # LiveKit's CLI installs its own root handler; a second one duplicates every log line.
    before = list(logging.getLogger().handlers)
    assert agent.startup_check(OA) == "Realtime provider: openai (gpt-realtime-2)"
    assert logging.getLogger().handlers == before


def test_azure(stub):
    build_realtime_model(AZ)
    assert core(stub) == [
        (
            "with_azure",
            {
                "azure_deployment": "dep",
                "azure_endpoint": "https://x.openai.azure.com",
                "api_key": "k",
                "voice": "marin",
            },
        )
    ]


def test_provider_normalized(stub):
    build_realtime_model({**AZ, "REALTIME_PROVIDER": " Azure "})
    assert stub.calls[0][0] == "with_azure"


def test_missing_and_empty_azure_vars_named_together(stub):
    with pytest.raises(ValueError, match="AZURE_OPENAI_ENDPOINT.*AZURE_OPENAI_API_KEY"):
        build_realtime_model(
            {"REALTIME_PROVIDER": "azure", "AZURE_OPENAI_DEPLOYMENT": "dep", "AZURE_OPENAI_API_KEY": ""}
        )
    assert stub.calls == []


def test_unknown_provider(stub):
    with pytest.raises(ValueError, match="openai.*azure"):
        build_realtime_model({**OA, "REALTIME_PROVIDER": "gemini"})
