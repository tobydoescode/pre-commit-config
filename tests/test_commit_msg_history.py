"""Tests for hooks/commit-msg-history.sh (the commit-msg-history hook).

The hook reads the PRE_COMMIT_* variables pre-commit sets at the pre-push
stage and walks the commits being pushed, rejecting any whose subject line
fails the conventional-commit pattern. Only the subject is checked; commit
bodies are allowed.

Each test creates a real git repo with controlled commits so the hook
can ``git rev-list`` and ``git log`` them.
"""

import subprocess

import pytest

from conftest import HOOKS_DIR, isolated_env, pre_commit_env

HOOK = "commit-msg-history.sh"
BAD = "bad message"


@pytest.fixture
def git_repo(tmp_path):
    """Create a bare + working git repo pair and return helpers.

    Returns a namespace with:
      - ``work``: path to the working repo
      - ``commit(message)``: create a commit and return its full SHA
      - ``run_hook(**variables)``: invoke the hook with the given
        ``PRE_COMMIT_*`` variables (``from_ref=...``, ``local_branch=...``)
    """

    bare = tmp_path / "remote.git"
    work = tmp_path / "work"

    subprocess.run(["git", "init", "--bare", "-b", "main", str(bare)], check=True, capture_output=True, env=isolated_env())
    subprocess.run(["git", "clone", str(bare), str(work)], check=True, capture_output=True, env=isolated_env())

    for cmd in [
        ["git", "config", "user.email", "test@test"],
        ["git", "config", "user.name", "Test"],
    ]:
        subprocess.run(cmd, cwd=work, check=True, capture_output=True, env=isolated_env())

    # seed commit so the branch exists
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


def _base(git_repo) -> str:
    """Return the SHA of origin/main, the remote side of the push range."""
    return subprocess.run(
        ["git", "rev-parse", "origin/main"],
        cwd=git_repo.work,
        env=isolated_env(),
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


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
    result = git_repo.run_hook(from_ref=_base(git_repo), to_ref=sha)
    assert result.returncode == 0, result.stderr


def test_multiple_valid_commits(git_repo):
    base = _base(git_repo)
    git_repo.commit("feat: first thing")
    sha = git_repo.commit("fix: second thing")
    result = git_repo.run_hook(from_ref=base, to_ref=sha)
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
    result = git_repo.run_hook(from_ref=_base(git_repo), to_ref=sha)
    assert result.returncode != 0


def test_valid_subject_with_body_passes(git_repo):
    sha = git_repo.commit("feat: add widget\n\nThis commit adds a widget.\nSecond body line.\n")
    result = git_repo.run_hook(from_ref=_base(git_repo), to_ref=sha)
    assert result.returncode == 0, result.stderr


def test_invalid_subject_with_body_fails(git_repo):
    sha = git_repo.commit("add widget\n\nfeat: this line is body, not subject\n")
    result = git_repo.run_hook(from_ref=_base(git_repo), to_ref=sha)
    assert result.returncode != 0
    assert "add widget" in result.stderr
    assert "Conventional Commits" in result.stderr


def test_one_bad_among_good(git_repo):
    """One bad commit in a range of otherwise good ones still fails."""
    base = _base(git_repo)
    git_repo.commit("feat: good one")
    git_repo.commit("bad message no type")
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
