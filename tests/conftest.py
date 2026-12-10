import pytest

from tests.fakes import FakeJob
from voice import agent


@pytest.fixture()
def job(monkeypatch):
    j = FakeJob()
    monkeypatch.setattr(agent, "get_job_context", lambda: j)
    return j


# ---------------------------------------------------------------- live Aura

_aura: dict[str, str | None] = {}


def _aura_problem() -> str | None:
    """Why the live instance in .env cannot be used, or None if it can. Checked once per run."""
    if "problem" not in _aura:
        import os

        from dotenv import load_dotenv
        from neo4j import GraphDatabase

        load_dotenv()
        try:
            with GraphDatabase.driver(
                os.environ["NEO4J_URI"],
                auth=(os.environ["NEO4J_USERNAME"], os.environ["NEO4J_PASSWORD"]),
                connection_timeout=5,
            ) as d:
                d.verify_connectivity()
            _aura["problem"] = None
        except Exception as e:  # missing .env, paused instance, network
            _aura["problem"] = f"{type(e).__name__}: {str(e)[:120]}"
    return _aura["problem"]


def pytest_configure(config):
    config.addinivalue_line("markers", "aura: runs against the live Aura instance in .env; skipped when it is unreachable")


def pytest_runtest_setup(item):
    if item.get_closest_marker("aura") and (problem := _aura_problem()):
        pytest.skip(f"Aura unreachable (paused?): {problem}")
