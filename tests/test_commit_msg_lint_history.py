"""Tests for hooks/commit-msg-lint-history.sh (the pre-push lint hook).

Checks header-max-length (72) and body-max-line-length (100) across all
commits being pushed, taken from the PRE_COMMIT_* variables pre-commit sets
at the pre-push stage.
"""

import subprocess

import pytest

from conftest import HOOKS_DIR, isolated_env, pre_commit_env

HOOK = "commit-msg-lint-history.sh"
BAD = "a" * 73


@pytest.fixture
def git_repo(tmp_path):
    """Create a bare + working git repo pair and return helpers."""

    bare = tmp_path / "remote.git"
    work = tmp_path / "work"

    subprocess.run(["git", "init", "--bare", "-b", "main", str(bare)], check=True, capture_output=True, env=isolated_env())
    subprocess.run(["git", "clone", str(bare), str(work)], check=True, capture_output=True, env=isolated_env())

    for cmd in [
        ["git", "config", "user.email", "test@test"],
        ["git", "config", "user.name", "Test"],
    ]:
        subprocess.run(cmd, cwd=work, check=True, capture_output=True, env=isolated_env())

    (work / "README").write_text("init\n")
    subprocess.run(["git", "add", "."], cwd=work, check=True, capture_output=True, env=isolated_env())
    subprocess.run(
        ["git", "commit", "-m", "feat: initial commit"],
        cwd=work,
        env=isolated_env(),
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "push", "-u", "origin", "main"],
        cwd=work,
        env=isolated_env(),
        check=True,
        capture_output=True,
    )

    class Repo:
        pass

    repo = Repo()
    repo.work = work

    def _commit(message: str) -> str:
        (work / "f").write_text(message)
        subprocess.run(["git", "add", "."], cwd=work, check=True, capture_output=True, env=isolated_env())
        subprocess.run(
            ["git", "commit", "--allow-empty-message", "-m", message],
            cwd=work,
            env=isolated_env(),
            check=True,
            capture_output=True,
        )
        return (
            subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=work,
                env=isolated_env(),
                capture_output=True,
                text=True,
                check=True,
            )
            .stdout.strip()
        )

    repo.commit = _commit

    def _run_hook(**variables: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["bash", str(HOOKS_DIR / HOOK)],
            env=pre_commit_env(**variables),
            stdin=subprocess.DEVNULL,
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
        env=isolated_env(),
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    result = git_repo.run_hook(from_ref=base, to_ref=sha)
    assert result.returncode == 0, result.stderr


def test_multiple_valid_commits(git_repo):
    base = subprocess.run(
        ["git", "rev-parse", "origin/main"],
        cwd=git_repo.work,
        env=isolated_env(),
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    git_repo.commit("feat: first thing")
    sha = git_repo.commit("fix: second thing\n\nshort body")
    result = git_repo.run_hook(from_ref=base, to_ref=sha)
    assert result.returncode == 0, result.stderr


# ── header-max-length violations ─────────────────────────────


def test_header_too_long(git_repo):
    sha = git_repo.commit("a" * 73)
    base = subprocess.run(
        ["git", "rev-parse", "origin/main"],
        cwd=git_repo.work,
        env=isolated_env(),
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    result = git_repo.run_hook(from_ref=base, to_ref=sha)
    assert result.returncode != 0
    assert "header too long" in result.stderr


# ── body-max-line-length violations ──────────────────────────


def test_body_line_too_long(git_repo):
    msg = "feat: ok header\n\n" + "b" * 101
    sha = git_repo.commit(msg)
    base = subprocess.run(
        ["git", "rev-parse", "origin/main"],
        cwd=git_repo.work,
        env=isolated_env(),
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    result = git_repo.run_hook(from_ref=base, to_ref=sha)
    assert result.returncode != 0
    assert "body line" in result.stderr


# ── both violations ──────────────────────────────────────────


def test_header_and_body_both_fail(git_repo):
    msg = "h" * 73 + "\n\n" + "b" * 101
    sha = git_repo.commit(msg)
    base = subprocess.run(
        ["git", "rev-parse", "origin/main"],
        cwd=git_repo.work,
        env=isolated_env(),
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    result = git_repo.run_hook(from_ref=base, to_ref=sha)
    assert result.returncode != 0
    assert "header too long" in result.stderr
    assert "body line" in result.stderr


# ── one bad among good ───────────────────────────────────────


def test_one_bad_among_good(git_repo):
    base = subprocess.run(
        ["git", "rev-parse", "origin/main"],
        cwd=git_repo.work,
        env=isolated_env(),
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    git_repo.commit("feat: good one")
    git_repo.commit("a" * 73)
    sha = git_repo.commit("fix: another good one")
    result = git_repo.run_hook(from_ref=base, to_ref=sha)
    assert result.returncode != 0


# ── no range: pre-commit set only the local branch ───────────


def test_local_branch_only_rejects_bad_commit(git_repo):
    """Without FROM/TO the hook checks commits not reachable from any remote."""
    git_repo.commit(BAD)
    git_repo.commit("fix: good tip")
    result = git_repo.run_hook(local_branch="refs/heads/main")
    assert result.returncode != 0
    assert BAD in result.stderr


def test_local_branch_only_accepts_good_commits(git_repo):
    git_repo.commit("fix: good tip")
    result = git_repo.run_hook(local_branch="refs/heads/main")
    assert result.returncode == 0, result.stderr


def test_no_variables_passes(git_repo):
    git_repo.commit(BAD)
    result = git_repo.run_hook()
    assert result.returncode == 0, result.stderr


def test_unknown_from_ref_fails(git_repo):
    """A failing `git rev-list` must abort the hook rather than check nothing."""
    sha = git_repo.commit("fix: good tip")
    result = git_repo.run_hook(from_ref="0" * 39 + "1", to_ref=sha)
    assert result.returncode != 0


# ── commits the push target already has ──────────────────────


def _git(git_repo, *args: str) -> str:
    return subprocess.run(
        ["git", *args],
        cwd=git_repo.work,
        env=isolated_env(),
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


def _publish_bad_commit(git_repo, remote: str) -> None:
    """Commit BAD on the current branch and push it to `remote`, adding it if needed."""
    if remote not in _git(git_repo, "remote").split():
        other = git_repo.work.parent / f"{remote}.git"
        _git(git_repo, "init", "--bare", "-b", "main", str(other))
        _git(git_repo, "remote", "add", remote, str(other))
    git_repo.commit(BAD)
    _git(git_repo, "push", remote, "HEAD:refs/heads/main")


def test_local_branch_checks_commits_only_another_remote_has(git_repo):
    _publish_bad_commit(git_repo, "other")
    result = git_repo.run_hook(local_branch="refs/heads/main", remote_name="origin")
    assert result.returncode != 0
    assert BAD in result.stderr


@pytest.mark.parametrize("name", [pytest.param({}, id="unset"), pytest.param({"remote_name": ""}, id="empty")])
def test_local_branch_without_remote_name_excludes_every_remote(git_repo, name):
    _publish_bad_commit(git_repo, "other")
    result = git_repo.run_hook(local_branch="refs/heads/main", **name)
    assert result.returncode == 0, result.stderr


def test_range_skips_commits_the_target_remote_has(git_repo):
    base = _git(git_repo, "rev-parse", "HEAD")
    _publish_bad_commit(git_repo, "origin")
    sha = git_repo.commit("fix: new work")
    result = git_repo.run_hook(from_ref=base, to_ref=sha, remote_name="origin")
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    "remote, name",
    [
        pytest.param("origin", {}, id="remote-name-unset"),
        pytest.param("origin", {"remote_name": ""}, id="remote-name-empty"),
        pytest.param("other", {"remote_name": "origin"}, id="only-on-another-remote"),
    ],
)
def test_range_still_checks_commits_the_target_is_not_known_to_have(git_repo, remote, name):
    base = _git(git_repo, "rev-parse", "HEAD")
    _publish_bad_commit(git_repo, remote)
    sha = git_repo.commit("fix: new work")
    result = git_repo.run_hook(from_ref=base, to_ref=sha, **name)
    assert result.returncode != 0
    assert BAD in result.stderr
