"""Tests for hooks/branch-name.sh (the branch-name pre-push hook).

The hook reads PRE_COMMIT_REMOTE_BRANCH, set by pre-commit at the pre-push
stage, and validates that the remote branch name is ``main``, ``master`` or
matches the naming convention:
  ^(feat|fix|build|docs|style|refactor|perf|test|chore|ci|revert)/[A-Za-z0-9._-]+$

No git repo is needed — the hook only inspects its environment.
"""

import subprocess

import pytest

from conftest import HOOKS_DIR, pre_commit_env

HOOK = "branch-name.sh"


def _run_hook(ref: str | None) -> subprocess.CompletedProcess:
    variables = {} if ref is None else {"remote_branch": ref}
    return subprocess.run(
        ["bash", str(HOOKS_DIR / HOOK)],
        env=pre_commit_env(**variables),
        stdin=subprocess.DEVNULL,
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
        pytest.param("main", id="main"),
        pytest.param("master", id="master"),
    ],
)
def test_valid_branch_names(branch):
    result = _run_hook(f"refs/heads/{branch}")
    assert result.returncode == 0, result.stderr


# ── invalid branch names ─────────────────────────────────────


@pytest.mark.parametrize(
    "branch",
    [
        pytest.param("commit-header-body-lint", id="no-type-prefix"),
        pytest.param("develop", id="develop"),
        pytest.param("my-feature", id="no-slash"),
        pytest.param("feature/thing", id="wrong-type"),
        pytest.param("feat/", id="empty-description"),
        pytest.param("feat/has space", id="space-in-name"),
    ],
)
def test_invalid_branch_names(branch):
    result = _run_hook(f"refs/heads/{branch}")
    assert result.returncode != 0
    assert "does not follow the pattern" in result.stderr


# ── refs that are not checked ────────────────────────────────


def test_tag_ref_passes():
    result = _run_hook("refs/tags/v1.0.0")
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("ref", [pytest.param(None, id="unset"), pytest.param("", id="empty")])
def test_no_remote_branch_passes(ref):
    result = _run_hook(ref)
    assert result.returncode == 0, result.stderr


def test_failure_says_main_and_master_are_allowed():
    result = _run_hook("refs/heads/bad-name")
    assert "`main` and `master` are always allowed" in result.stderr
