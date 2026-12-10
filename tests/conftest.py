import pytest

from tests.fakes import FakeJob
from voice import agent


@pytest.fixture()
def job(monkeypatch):
    j = FakeJob()
    monkeypatch.setattr(agent, "get_job_context", lambda: j)
    return j
