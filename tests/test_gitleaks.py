"""Tests for the gitleaks hook.

The hook runs the system `gitleaks` binary, so these tests run the manifest's own
`entry` command against throwaway git repos. They are skipped when gitleaks is
not installed (e.g. a CI image without it).
"""

import shlex
import shutil
import subprocess

import pytest

from conftest import isolated_env, manifest_hook

# Assembled at runtime so neither this file nor its compiled .pyc contains a secret-shaped
# string for scanners to flag ("a" + "b" would be constant-folded into the bytecode).
FAKE_AWS_KEY = "".join(["AKIA", "Z7Q3N5R2W4XK6LPM"])

pytestmark = pytest.mark.skipif(shutil.which("gitleaks") is None, reason="gitleaks not installed")


def git(repo, *args):
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        cwd=repo, env=isolated_env(), check=True, capture_output=True,
    )


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q")
    return tmp_path


def run_entry(repo) -> subprocess.CompletedProcess:
    entry = shlex.split(manifest_hook("gitleaks")["entry"])
    return subprocess.run(entry, cwd=repo, env=isolated_env(), capture_output=True, text=True)


def test_manifest_uses_system_binary():
    hook = manifest_hook("gitleaks")
    assert hook["language"] == "system"
    assert hook["pass_filenames"] == "false"
    assert hook["entry"].startswith("gitleaks git ")


def test_passes_on_clean_staged_change(repo):
    (repo / "app.py").write_text("print('hello')\n")
    git(repo, "add", "app.py")
    result = run_entry(repo)
    assert result.returncode == 0, result.stdout + result.stderr


def test_fails_on_staged_secret_and_redacts_it(repo):
    (repo / "config.py").write_text(f'AWS_ACCESS_KEY_ID = "{FAKE_AWS_KEY}"\n')
    git(repo, "add", "config.py")
    result = run_entry(repo)
    output = result.stdout + result.stderr
    assert result.returncode != 0, output
    assert "config.py" in output
    assert FAKE_AWS_KEY not in output  # --redact


def test_ignores_unstaged_secret(repo):
    (repo / "app.py").write_text("print('hello')\n")
    git(repo, "add", "app.py")
    (repo / "notes.py").write_text(f'KEY = "{FAKE_AWS_KEY}"\n')  # not staged
    result = run_entry(repo)
    assert result.returncode == 0, result.stdout + result.stderr
