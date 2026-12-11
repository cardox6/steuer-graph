"""The agent starts the way the README says: `python voice/agent.py ...`, from the repo root."""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_the_agent_finds_its_own_package_when_run_as_a_script():
    # Run as a script, Python puts voice/ on the path, not the repo root, so
    # `from voice.feed import ...` fails unless the agent adds the root itself.
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    done = subprocess.run(
        [sys.executable, "voice/agent.py", "--help"],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=120,
    )
    assert "No module named 'voice'" not in done.stderr
