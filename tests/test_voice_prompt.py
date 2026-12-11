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


def test_prompt_sends_worth_questions_to_paragraph_erklaeren():
    line = next(l for l in agent.INSTRUCTIONS.splitlines() if "lohnt" in l)
    assert "paragraph_erklaeren" in line


def test_prompt_checks_arrivals_against_the_last_call():
    line = next(l for l in agent.INSTRUCTIONS.splitlines() if "angekommen" in l)
    assert "status_abfragen" in line and "letzten Anruf" in line


def test_prompt_names_both_deadlines():
    line = next(l for l in agent.INSTRUCTIONS.splitlines() if "Kanzlei-Frist" in l)
    assert "Abgabefrist" in line and "beide" in line


def test_prompt_sends_counts_questions_to_paragraph_erklaeren():
    # Call 1, line 4: "zählen die auch?" got a vague counter-question and no lookup.
    line = next(l for l in agent.INSTRUCTIONS.splitlines() if "lohnt" in l)
    assert "zählt" in line and "absetzbar" in line


def test_prompt_uses_the_name_from_the_graph_not_the_heard_one():
    # Call 1: the model heard "Bruckner"; the graph knows "Jonas Brückner".
    line = next(l for l in agent.INSTRUCTIONS.splitlines() if "Schreibweise" in l)
    assert "status_abfragen" in line and "Namen" in line


def test_prompt_ties_any_status_question_to_the_last_call():
    # Call 1, line 2: "wie es um meine Steuererklärung steht" is a status question too.
    line = next(l for l in agent.INSTRUCTIONS.splitlines() if "angekommen" in l)
    assert "Stand" in line and "fehlt" in line


def test_prompt_names_both_deadlines_even_when_asked_for_one():
    line = next(l for l in agent.INSTRUCTIONS.splitlines() if "Kanzlei-Frist" in l)
    assert "nur nach einer" in line
