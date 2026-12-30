"""Tests for hooks/commit-msg-lint-history.sh (the pre-push lint hook).

Checks header-max-length (72) and body-max-line-length (100) across all
commits in a push range.
"""

import subprocess
import textwrap
from pathlib import Path

import pytest

HOOK = "commit-msg-lint-history.sh"
HOOKS_DIR = Path(__file__).resolve().parent.parent / "hooks"

ZERO = "0" * 40


@pytest.fixture
def git_repo(tmp_path):
    """Create a bare + working git repo pair and return helpers."""

    bare = tmp_path / "remote.git"
    work = tmp_path / "work"

    subprocess.run(["git", "init", "--bare", "-b", "main", str(bare)], check=True, capture_output=True)
    subprocess.run(["git", "clone", str(bare), str(work)], check=True, capture_output=True)

    for cmd in [
        ["git", "config", "user.email", "test@test"],
        ["git", "config", "user.name", "Test"],
    ]:
        subprocess.run(cmd, cwd=work, check=True, capture_output=True)

    (work / "README").write_text("init\n")
    subprocess.run(["git", "add", "."], cwd=work, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "feat: initial commit"],
        cwd=work,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "push", "-u", "origin", "main"],
        cwd=work,
        check=True,
        capture_output=True,
    )

    class Repo:
        pass

    repo = Repo()
    repo.work = work

    def _commit(message: str) -> str:
        (work / "f").write_text(message)
        subprocess.run(["git", "add", "."], cwd=work, check=True, capture_output=True)
        subprocess.run(
            ["git", "commit", "--allow-empty-message", "-m", message],
            cwd=work,
            check=True,
            capture_output=True,
        )
        return (
            subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=work,
                capture_output=True,
                text=True,
                check=True,
            )
            .stdout.strip()
        )

    repo.commit = _commit

    def _run_hook(local_sha: str, remote_sha: str) -> subprocess.CompletedProcess:
        stdin_line = f"refs/heads/main {local_sha} refs/heads/main {remote_sha}\n"
        script = HOOKS_DIR / HOOK
        return subprocess.run(
            ["bash", str(script)],
            input=stdin_line,
            capture_output=True,
            text=True,
            cwd=work,
        )

    repo.run_hook = _run_hook

    return repo


# ── valid pushes ──────────────────────────────────────────────


@pytest.mark.parametrize(
    "message",
    [
        "fix: short header",
        "a" * 72,
        "feat: with body\n\n" + "x" * 100,
    ],
)
def test_single_valid_commit(git_repo, message):
    sha = git_repo.commit(message)
    base = subprocess.run(
        ["git", "rev-parse", "origin/main"],
        cwd=git_repo.work,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    result = git_repo.run_hook(sha, base)
    assert result.returncode == 0, result.stderr


def test_multiple_valid_commits(git_repo):
    base = subprocess.run(
        ["git", "rev-parse", "origin/main"],
        cwd=git_repo.work,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    git_repo.commit("feat: first thing")
    sha = git_repo.commit("fix: second thing\n\nshort body")
    result = git_repo.run_hook(sha, base)
    assert result.returncode == 0, result.stderr


# ── header-max-length violations ─────────────────────────────


def test_header_too_long(git_repo):
    sha = git_repo.commit("a" * 73)
    base = subprocess.run(
        ["git", "rev-parse", "origin/main"],
        cwd=git_repo.work,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    result = git_repo.run_hook(sha, base)
    assert result.returncode != 0
    assert "header too long" in result.stderr


# ── body-max-line-length violations ──────────────────────────


def test_body_line_too_long(git_repo):
    msg = "feat: ok header\n\n" + "b" * 101
    sha = git_repo.commit(msg)
    base = subprocess.run(
        ["git", "rev-parse", "origin/main"],
        cwd=git_repo.work,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    result = git_repo.run_hook(sha, base)
    assert result.returncode != 0
    assert "body line" in result.stderr


# ── both violations ──────────────────────────────────────────


def test_header_and_body_both_fail(git_repo):
    msg = "h" * 73 + "\n\n" + "b" * 101
    sha = git_repo.commit(msg)
    base = subprocess.run(
        ["git", "rev-parse", "origin/main"],
        cwd=git_repo.work,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    result = git_repo.run_hook(sha, base)
    assert result.returncode != 0
    assert "header too long" in result.stderr
    assert "body line" in result.stderr


# ── one bad among good ───────────────────────────────────────


def test_one_bad_among_good(git_repo):
    base = subprocess.run(
        ["git", "rev-parse", "origin/main"],
        cwd=git_repo.work,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    git_repo.commit("feat: good one")
    git_repo.commit("a" * 73)
    sha = git_repo.commit("fix: another good one")
    result = git_repo.run_hook(sha, base)
    assert result.returncode != 0


# ── edge: branch deletion ────────────────────────────────────


def test_branch_deletion_is_ignored(git_repo):
    result = git_repo.run_hook(ZERO, "abc1234abc1234abc1234abc1234abc1234abc123")
    assert result.returncode == 0


# ── edge: new branch ─────────────────────────────────────────


def test_new_branch_with_bad_commit(git_repo):
    sha = git_repo.commit("a" * 73)
    result = git_repo.run_hook(sha, ZERO)
    assert result.returncode != 0
