"""Shared test helpers for the pre-commit hooks.

As more hooks are added, tests for each hook live in their own
`tests/test_<hook>.py` module and reuse `run_hook` from here.
"""

import os
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
HOOKS_DIR = REPO_ROOT / "hooks"


def manifest_hook(hook_id: str) -> dict:
    """Minimal reader for one hook's flat `key: value` fields in .pre-commit-hooks.yaml."""
    hook, current = {}, None
    for line in (REPO_ROOT / ".pre-commit-hooks.yaml").read_text().splitlines():
        if line.startswith("- id: "):
            current = line[len("- id: "):].strip()
            continue
        if current == hook_id and line.startswith("  ") and ":" in line:
            key, _, value = line.strip().partition(":")
            hook[key] = value.strip()
    return hook


def pre_commit_env(**variables: str) -> dict:
    """The inherited environment with only the given PRE_COMMIT_* variables set."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("PRE_COMMIT_")}
    env.update({f"PRE_COMMIT_{k.upper()}": v for k, v in variables.items()})
    return env


@pytest.fixture
def run_hook(tmp_path):
    """Return a callable that runs a hook script and returns its CompletedProcess.

    The hook is invoked via ``bash`` so tests don't depend on the executable
    bit being set. Any positional args after the script name are passed through.
    """

    def _run(script_name: str, *args: str) -> subprocess.CompletedProcess:
        script = HOOKS_DIR / script_name
        return subprocess.run(
            ["bash", str(script), *args],
            capture_output=True,
            text=True,
        )

    return _run


@pytest.fixture
def commit_msg_file(tmp_path):
    """Return a callable that writes a commit message to a temp file and returns its path."""

    def _write(message: str) -> str:
        path = tmp_path / "COMMIT_EDITMSG"
        path.write_text(message + "\n")
        return str(path)

    return _write
