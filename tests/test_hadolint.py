"""Tests for the hadolint hook.

The hook runs the system `hadolint` binary, so these tests run the manifest's own
`entry` command against throwaway Dockerfiles. They are skipped when hadolint is not
installed (e.g. a CI image without it).
"""

import shlex
import shutil
import subprocess

import pytest

from conftest import isolated_env, manifest_hook

pytestmark = pytest.mark.skipif(shutil.which("hadolint") is None, reason="hadolint not installed")


def run_entry(path) -> subprocess.CompletedProcess:
    entry = shlex.split(manifest_hook("hadolint")["entry"])
    return subprocess.run(
        [*entry, str(path)], env=isolated_env(), capture_output=True, text=True
    )


def test_manifest_uses_system_binary_on_dockerfiles_only():
    hook = manifest_hook("hadolint")
    assert hook["language"] == "system"
    assert hook["entry"] == "hadolint"
    assert hook["types"] == "[dockerfile]"


def test_passes_on_a_clean_dockerfile(tmp_path):
    dockerfile = tmp_path / "Dockerfile"
    dockerfile.write_text('FROM debian:12-slim\nUSER 65532\nENTRYPOINT ["/bin/true"]\n')
    result = run_entry(dockerfile)
    assert result.returncode == 0, result.stdout + result.stderr


def test_fails_on_a_dockerfile_error(tmp_path):
    dockerfile = tmp_path / "Dockerfile"
    dockerfile.write_text("FROM debian:12-slim\nRUN cd /tmp\nRUN cd /var\nMAINTAINER x\nCMD true &&\n")
    result = run_entry(dockerfile)
    assert result.returncode != 0, result.stdout + result.stderr
