"""A Realtime model generates its own audio, so the configured voice is only a
starting point: gpt-realtime-mini drifted in pitch and tone mid-call although
Azure kept reporting voice=marin. The prompt has to describe how Lena sounds,
including after tool results, where the drift showed up."""

from voice import agent


def test_prompt_describes_one_steady_voice():
    prompt = agent.INSTRUCTIONS
    assert "Stimme" in prompt
    assert "gleichbleibend" in prompt
    assert "Werkzeug" in prompt.split("Stimme", 1)[1]  # covers the turn after a lookup
