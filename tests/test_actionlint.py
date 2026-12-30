"""Tests for the actionlint hook.

The hook runs the system `actionlint` binary, so the tests that run it use the manifest's
own `entry` command against throwaway workflows. Those are skipped when actionlint is not
installed (e.g. a CI image without it); the manifest and `files` regex tests always run.
"""

import re
import shlex
import shutil
import subprocess

import pytest

from conftest import isolated_env, manifest_hook

needs_actionlint = pytest.mark.skipif(
    shutil.which("actionlint") is None, reason="actionlint not installed"
)

FILES = re.compile(manifest_hook("actionlint")["files"])


def run_entry(path) -> subprocess.CompletedProcess:
    entry = shlex.split(manifest_hook("actionlint")["entry"])
    return subprocess.run(
        [*entry, str(path)], env=isolated_env(), capture_output=True, text=True
    )


def write_workflow(tmp_path, content):
    workflow = tmp_path / ".github/workflows/x.yml"
    workflow.parent.mkdir(parents=True)
    workflow.write_text(content)
    return workflow


def test_manifest_uses_system_binary_on_workflows_only():
    hook = manifest_hook("actionlint")
    assert hook["language"] == "system"
    assert hook["entry"] == "actionlint"
    assert hook["stages"] == "[pre-commit]"


@pytest.mark.parametrize("path", [".github/workflows/ci.yml", ".github/workflows/release.yaml"])
def test_files_filter_matches_workflows(path):
    assert FILES.search(path)


@pytest.mark.parametrize("path", [
    ".github/dependabot.yml",
    ".github/workflows/sub/ci.yml",
    "docs/.github/workflows/ci.yml",
    ".github/workflows/README.md",
    "action.yml",
])
def test_files_filter_ignores_everything_else(path):
    assert not FILES.search(path)


@needs_actionlint
def test_passes_on_a_clean_workflow(tmp_path):
    workflow = write_workflow(
        tmp_path,
        "on: push\njobs:\n  build:\n    runs-on: ubuntu-latest\n    steps:\n      - run: echo hi\n",
    )
    result = run_entry(workflow)
    assert result.returncode == 0, result.stdout + result.stderr


@needs_actionlint
def test_fails_on_a_broken_workflow(tmp_path):
    workflow = write_workflow(
        tmp_path,
        "on: push\njobs:\n  build:\n    steps:\n      - run: echo hi\n",
    )
    result = run_entry(workflow)
    assert result.returncode != 0, result.stdout + result.stderr
