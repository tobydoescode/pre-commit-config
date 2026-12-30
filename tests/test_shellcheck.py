"""Tests for the shellcheck hook.

The hook runs the system `shellcheck` binary, so these tests run the manifest's own
`entry` command against throwaway scripts. They are skipped when shellcheck is not
installed (e.g. a CI image without it).
"""

import shlex
import shutil
import subprocess

import pytest

from conftest import isolated_env, manifest_hook

pytestmark = pytest.mark.skipif(shutil.which("shellcheck") is None, reason="shellcheck not installed")


def run_entry(path) -> subprocess.CompletedProcess:
    entry = shlex.split(manifest_hook("shellcheck")["entry"])
    return subprocess.run(
        [*entry, str(path)], env=isolated_env(), capture_output=True, text=True
    )


def test_manifest_uses_system_binary_on_shell_files_only():
    hook = manifest_hook("shellcheck")
    assert hook["language"] == "system"
    assert hook["entry"] == "shellcheck"
    assert hook["types"] == "[shell]"


def test_passes_on_a_clean_script(tmp_path):
    script = tmp_path / "ok.sh"
    script.write_text('#!/usr/bin/env bash\nset -euo pipefail\necho "$HOME"\n')
    result = run_entry(script)
    assert result.returncode == 0, result.stdout + result.stderr


def test_fails_on_an_unquoted_expansion(tmp_path):
    script = tmp_path / "bad.sh"
    script.write_text("#!/usr/bin/env bash\nrm -rf $1/*\n")
    result = run_entry(script)
    assert result.returncode != 0, result.stdout + result.stderr
