"""Tests for hooks/commit-msg-history.sh (the commit-msg-history hook).

The hook reads git's pre-push stdin format
(``local_ref local_sha remote_ref remote_sha``) and walks commits in
the push range, rejecting any whose *full* message fails the
conventional-commit pattern under ``grep -Eqz`` (i.e. multi-line
bodies cause failure — matching GitLab's server-side behaviour).

Each test creates a real git repo with controlled commits so the hook
can ``git rev-list`` and ``git log`` them.
"""

import subprocess
import textwrap
from pathlib import Path

import pytest

HOOK = "commit-msg-history.sh"
HOOKS_DIR = Path(__file__).resolve().parent.parent / "hooks"

ZERO = "0" * 40


@pytest.fixture
def git_repo(tmp_path):
    """Create a bare + working git repo pair and return helpers.

    Returns a namespace with:
      - ``work``: path to the working repo
      - ``commit(message)``: create a commit and return its full SHA
      - ``run_hook(local_sha, remote_sha)``: invoke the hook with the
        given push range piped on stdin
    """

    bare = tmp_path / "remote.git"
    work = tmp_path / "work"

    subprocess.run(["git", "init", "--bare", "-b", "main", str(bare)], check=True, capture_output=True)
    subprocess.run(["git", "clone", str(bare), str(work)], check=True, capture_output=True)

    for cmd in [
        ["git", "config", "user.email", "test@test"],
        ["git", "config", "user.name", "Test"],
    ]:
        subprocess.run(cmd, cwd=work, check=True, capture_output=True)

    # seed commit so the branch exists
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


# ── valid pushes ────────────────────────────────────────────────


@pytest.mark.parametrize(
    "message",
    [
        "feat(auth): add token refresh endpoint",
        "fix: handle empty response body",
        "refactor(api)!: drop deprecated v1 routes",
        "Merge branch 'main' into feature",
        'Revert "feat: something"',
        "ci: bump runner image",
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
    sha = git_repo.commit("fix: second thing")
    result = git_repo.run_hook(sha, base)
    assert result.returncode == 0, result.stderr


# ── invalid pushes ──────────────────────────────────────────────


@pytest.mark.parametrize(
    "message",
    [
        pytest.param("wip: messing about", id="bad-type"),
        pytest.param("feat: Add uppercase", id="uppercase-subject"),
        pytest.param("feat add thing", id="no-colon"),
        pytest.param("feat: " + "a" * 71, id="subject-too-long"),
    ],
)
def test_single_invalid_commit(git_repo, message):
    sha = git_repo.commit(message)
    base = subprocess.run(
        ["git", "rev-parse", "origin/main"],
        cwd=git_repo.work,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    result = git_repo.run_hook(sha, base)
    assert result.returncode != 0


def test_multiline_body_fails(git_repo):
    """A valid subject with a body fails — this is the main case the hook exists for."""
    msg = textwrap.dedent("""\
        feat: add widget

        This commit adds a widget to the frobulator.
    """)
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
    assert "fail the GitLab commit-message pattern" in result.stderr


def test_one_bad_among_good(git_repo):
    """One bad commit in a range of otherwise good ones still fails."""
    base = subprocess.run(
        ["git", "rev-parse", "origin/main"],
        cwd=git_repo.work,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    git_repo.commit("feat: good one")
    git_repo.commit("bad message no type")
    sha = git_repo.commit("fix: another good one")
    result = git_repo.run_hook(sha, base)
    assert result.returncode != 0


# ── edge: branch deletion ──────────────────────────────────────


def test_branch_deletion_is_ignored(git_repo):
    """Deleting a remote branch (local_sha all zeros) should pass."""
    result = git_repo.run_hook(ZERO, "abc1234abc1234abc1234abc1234abc1234abc123")
    assert result.returncode == 0


# ── edge: new branch ───────────────────────────────────────────


def test_new_branch_checks_all_unreachable_commits(git_repo):
    """When remote_sha is all zeros the hook checks commits not reachable from any remote."""
    sha = git_repo.commit("bad message")
    result = git_repo.run_hook(sha, ZERO)
    assert result.returncode != 0
