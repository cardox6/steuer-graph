"""REALTIME_PROVIDER picks OpenAI or Azure OpenAI for the voice agent (no network)."""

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


def test_default_is_openai(stub):
    build_realtime_model({})
    assert stub.calls == [("init", {"model": "gpt-realtime-2", "voice": "marin"})]


def test_openai_ignores_azure_vars(stub):
    build_realtime_model({**AZ, "REALTIME_PROVIDER": "openai"})
    assert stub.calls == [("init", {"model": "gpt-realtime-2", "voice": "marin"})]


def test_azure(stub):
    build_realtime_model(AZ)
    assert stub.calls == [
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
        build_realtime_model({"REALTIME_PROVIDER": "gemini"})
