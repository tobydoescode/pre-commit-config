"""Tests for hooks/branch-name.sh (the branch-name pre-push hook).

The hook reads git's pre-push stdin format and validates that the
remote branch name matches the GitLab naming convention:
  ^(feat|fix|build|docs|style|refactor|perf|test|chore|ci|revert)/[A-Za-z0-9._-]+$

No git repo is needed — the hook only inspects stdin, not git history.
"""

import subprocess
from pathlib import Path

import pytest

HOOK = "branch-name.sh"
HOOKS_DIR = Path(__file__).resolve().parent.parent / "hooks"

ZERO = "0" * 40
FAKE_SHA = "a" * 40


def _run_hook(branch: str, *, deletion: bool = False) -> subprocess.CompletedProcess:
    local_sha = ZERO if deletion else FAKE_SHA
    stdin_line = f"refs/heads/{branch} {local_sha} refs/heads/{branch} {FAKE_SHA}\n"
    script = HOOKS_DIR / HOOK
    return subprocess.run(
        ["bash", str(script)],
        input=stdin_line,
        capture_output=True,
        text=True,
    )


# ── valid branch names ───────────────────────────────────────


@pytest.mark.parametrize(
    "branch",
    [
        pytest.param("feat/add-auth", id="feat-kebab"),
        pytest.param("fix/login-bug", id="fix-kebab"),
        pytest.param("fix/bug.123", id="fix-with-dot"),
        pytest.param("chore/bump-deps", id="chore"),
        pytest.param("ci/update-pipeline", id="ci"),
        pytest.param("refactor/api-v2", id="refactor"),
        pytest.param("docs/readme", id="docs"),
        pytest.param("build/docker_image", id="underscore"),
        pytest.param("revert/bad-merge", id="revert"),
        pytest.param("perf/query-optimization", id="perf"),
        pytest.param("test/add-unit-tests", id="test"),
        pytest.param("style/lint-fixes", id="style"),
    ],
)
def test_valid_branch_names(branch):
    result = _run_hook(branch)
    assert result.returncode == 0, result.stderr


# ── invalid branch names ─────────────────────────────────────


@pytest.mark.parametrize(
    "branch",
    [
        pytest.param("commit-header-body-lint", id="no-type-prefix"),
        pytest.param("main", id="main"),
        pytest.param("develop", id="develop"),
        pytest.param("my-feature", id="no-slash"),
        pytest.param("feature/thing", id="wrong-type"),
        pytest.param("feat/", id="empty-description"),
        pytest.param("feat/has space", id="space-in-name"),
    ],
)
def test_invalid_branch_names(branch):
    result = _run_hook(branch)
    assert result.returncode != 0
    assert "does not follow the pattern" in result.stderr


# ── branch deletion is ignored ────────────────────────────────


def test_branch_deletion_is_ignored():
    result = _run_hook("bad-name", deletion=True)
    assert result.returncode == 0


# ── multiple refs in one push ────────────────────────────────


def test_one_bad_ref_among_good():
    stdin_lines = (
        f"refs/heads/feat/good {FAKE_SHA} refs/heads/feat/good {FAKE_SHA}\n"
        f"refs/heads/bad-name {FAKE_SHA} refs/heads/bad-name {FAKE_SHA}\n"
    )
    script = HOOKS_DIR / HOOK
    result = subprocess.run(
        ["bash", str(script)],
        input=stdin_lines,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "bad-name" in result.stderr
