"""End-to-end tests of the pre-push hooks: a real `git push` run through pre-commit.

Each test uses a bare remote and a working clone under `tmp_path`. The hooks are
declared as `repo: local` with this repo's scripts and the manifest's settings.
"""

import re
import subprocess
import sys

import pytest

from conftest import REPO_ROOT, manifest_hook, pre_commit_env

HOOK_IDS = ["branch-name", "commit-msg-history", "commit-msg-lint-history"]


def _config() -> str:
    lines = ["repos:", "  - repo: local", "    hooks:"]
    for hook_id in HOOK_IDS:
        hook = manifest_hook(hook_id)
        lines += [
            f"      - id: {hook_id}",
            f"        entry: {REPO_ROOT / hook['entry']}",
            "        language: script",
        ]
        lines += [
            f"        {key}: {hook[key]}"
            for key in ("name", "stages", "always_run", "pass_filenames")
            if key in hook
        ]
    return "\n".join(lines) + "\n"


class Repo:
    def __init__(self, tmp_path):
        self.remote = tmp_path / "remote.git"
        self.work = tmp_path / "work"
        # pre_commit_env isolates git; a private home keeps the user's pre-commit cache out.
        self.env = pre_commit_env(home=str(tmp_path / "pre-commit-home"))

        self._run("git", "init", "--bare", "-b", "main", str(self.remote), cwd=tmp_path)
        self._run("git", "clone", str(self.remote), str(self.work), cwd=tmp_path)
        self.git("config", "user.email", "test@test")
        self.git("config", "user.name", "Test")
        self.git("checkout", "-b", "main")
        (self.work / ".pre-commit-config.yaml").write_text(_config())
        self.git("add", ".pre-commit-config.yaml")
        self.git("commit", "-m", "chore: initial commit")
        self._run(sys.executable, "-m", "pre_commit", "install", "--hook-type", "pre-push")

    def _run(self, *cmd, cwd=None, check=True):
        return subprocess.run(
            cmd, cwd=cwd or self.work, env=self.env, check=check, capture_output=True, text=True
        )

    def git(self, *args):
        return self._run("git", *args)

    def commit(self, message: str):
        with (self.work / "file").open("a") as f:
            f.write(message + "\n")
        self.git("add", "file")
        self.git("commit", "-m", message)

    def push(self, ref: str) -> tuple[int, str]:
        result = self._run("git", "push", "origin", ref, check=False)
        return result.returncode, result.stdout + result.stderr

    def remote_has(self, ref: str) -> bool:
        result = self._run(
            "git", "--git-dir", str(self.remote), "rev-parse", "--verify", "--quiet", ref, check=False
        )
        return result.returncode == 0


@pytest.fixture
def repo(tmp_path):
    return Repo(tmp_path)


@pytest.fixture
def pushed_repo(repo):
    """A repo whose `main` is already on the remote."""
    code, output = repo.push("main")
    assert code == 0, output
    return repo


def _passed(name: str, output: str) -> bool:
    return re.search(rf"^{re.escape(name)}\.+Passed$", output, re.M) is not None


def test_first_push_of_main_with_good_commits_succeeds(repo):
    repo.commit("feat: add a thing")
    code, output = repo.push("main")
    assert code == 0, output
    for hook_id in HOOK_IDS:
        assert _passed(manifest_hook(hook_id)["name"], output), output
    assert repo.remote_has("refs/heads/main")


def test_bad_branch_name_is_rejected(pushed_repo):
    pushed_repo.git("checkout", "-b", "bad-name")
    pushed_repo.commit("feat: add a thing")
    code, output = pushed_repo.push("bad-name")
    assert code != 0, output
    assert "does not follow the pattern" in output
    assert not pushed_repo.remote_has("refs/heads/bad-name")


def test_bad_subject_on_new_branch_off_pushed_main_is_rejected(pushed_repo):
    pushed_repo.git("checkout", "-b", "feat/thing")
    pushed_repo.commit("not a conventional subject")
    code, output = pushed_repo.push("feat/thing")
    assert code != 0, output
    assert "not a conventional subject" in output
    assert not pushed_repo.remote_has("refs/heads/feat/thing")


def test_bad_subject_on_first_push_is_rejected(repo):
    repo.commit("not a conventional subject")
    code, output = repo.push("main")
    assert code != 0, output
    assert "not a conventional subject" in output
    assert not repo.remote_has("refs/heads/main")


def test_overlong_header_is_rejected(pushed_repo):
    pushed_repo.git("checkout", "-b", "feat/long")
    pushed_repo.commit("feat: " + "a" * 67)
    code, output = pushed_repo.push("feat/long")
    assert code != 0, output
    assert "header too long" in output
    assert not pushed_repo.remote_has("refs/heads/feat/long")


def test_commit_with_body_on_valid_branch_succeeds(pushed_repo):
    pushed_repo.git("checkout", "-b", "feat/body")
    pushed_repo.commit("feat: add a thing\n\nWith a body explaining why.")
    code, output = pushed_repo.push("feat/body")
    assert code == 0, output
    for hook_id in HOOK_IDS:
        assert _passed(manifest_hook(hook_id)["name"], output), output
    assert pushed_repo.remote_has("refs/heads/feat/body")


def test_tag_push_is_not_blocked_by_branch_name(pushed_repo):
    # The tagged commit must be unpushed, or pre-commit runs no hooks at all.
    pushed_repo.commit("feat: add a thing")
    pushed_repo.git("tag", "v1.0.0")
    code, output = pushed_repo.push("v1.0.0")
    assert code == 0, output
    assert _passed(manifest_hook("branch-name")["name"], output), output
    assert pushed_repo.remote_has("refs/tags/v1.0.0")


def test_empty_commit_with_bad_subject_is_rejected(pushed_repo):
    pushed_repo.git("checkout", "-b", "feat/empty")
    pushed_repo.git("commit", "--allow-empty", "-m", "empty and unconventional")
    code, output = pushed_repo.push("feat/empty")
    assert code != 0, output
    assert "empty and unconventional" in output
    assert not pushed_repo.remote_has("refs/heads/feat/empty")


# ── commits the remote already has ───────────────────────────

# A bad subject and a header over 72 characters, so both history hooks would report it.
PUBLISHED = "Server side squash merge " + "p" * 60


def _rebase_onto_published_main(repo, tmp_path, message: str) -> tuple[int, str]:
    """Push `feat/a`, move the remote `main` from another clone, rebase, add, force-push."""
    repo.git("checkout", "-b", "feat/a")
    repo.commit("feat: start a thing")
    code, output = repo.push("feat/a")
    assert code == 0, output

    other = tmp_path / "other"
    repo._run("git", "clone", str(repo.remote), str(other), cwd=tmp_path)
    (other / "elsewhere").write_text("merged on the server\n")
    repo._run("git", "add", "elsewhere", cwd=other)
    identity = ("-c", "user.name=Other", "-c", "user.email=other@test")
    repo._run("git", *identity, "commit", "-m", PUBLISHED, cwd=other)
    repo._run("git", "push", "origin", "main", cwd=other)

    repo.git("fetch", "origin")
    repo.git("rebase", "origin/main")
    repo.commit(message)
    result = repo._run("git", "push", "--force", "origin", "feat/a", check=False)
    return result.returncode, result.stdout + result.stderr


def test_force_push_after_rebase_ignores_published_commits(pushed_repo, tmp_path):
    code, output = _rebase_onto_published_main(pushed_repo, tmp_path, "fix: a good follow-up")
    assert code == 0, output
    for hook_id in HOOK_IDS:
        assert _passed(manifest_hook(hook_id)["name"], output), output


def test_force_push_after_rebase_reports_only_the_new_commit(pushed_repo, tmp_path):
    own = "my own unconventional commit " + "m" * 60
    code, output = _rebase_onto_published_main(pushed_repo, tmp_path, own)
    assert code != 0, output
    assert own in output
    assert PUBLISHED not in output
