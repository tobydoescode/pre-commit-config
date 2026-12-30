"""Tests for hooks/commit-msg-lint.sh (the commit-msg-lint hook).

Checks header-max-length (72) and body-max-line-length (100).
"""

import subprocess
import textwrap

import pytest

from conftest import HOOKS_DIR, isolated_env

HOOK = "commit-msg-lint.sh"


# ── header-max-length ─────────────────────────────────────────


@pytest.mark.parametrize(
    "message",
    [
        pytest.param("fix: short", id="short"),
        pytest.param("a" * 72, id="exactly-72"),
        pytest.param("feat(auth): " + "a" * 60, id="with-scope"),
    ],
)
def test_header_within_limit(run_hook, commit_msg_file, message):
    result = run_hook(HOOK, commit_msg_file(message))
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    "message",
    [
        pytest.param("a" * 73, id="73-chars"),
        pytest.param("feat: " + "a" * 68, id="type-prefix-pushes-over"),
    ],
)
def test_header_over_limit(run_hook, commit_msg_file, message):
    result = run_hook(HOOK, commit_msg_file(message))
    assert result.returncode != 0
    assert "header-max-length" in result.stderr


# ── body-max-line-length ──────────────────────────────────────


def test_body_lines_within_limit(run_hook, commit_msg_file):
    msg = textwrap.dedent("""\
        feat: add widget

        This line is fine.
        {}
    """).format("b" * 100)
    result = run_hook(HOOK, commit_msg_file(msg))
    assert result.returncode == 0, result.stderr


def test_body_line_over_limit(run_hook, commit_msg_file):
    msg = textwrap.dedent("""\
        feat: add widget

        {}
    """).format("b" * 101)
    result = run_hook(HOOK, commit_msg_file(msg))
    assert result.returncode != 0
    assert "body-max-line-length" in result.stderr


def test_multiple_body_lines_over_limit(run_hook, commit_msg_file):
    msg = "feat: add widget\n\n{}\nok line\n{}".format("x" * 101, "y" * 120)
    result = run_hook(HOOK, commit_msg_file(msg))
    assert result.returncode != 0
    assert result.stderr.count("body-max-line-length") == 2


# ── both violations at once ──────────────────────────────────


def test_header_and_body_both_fail(run_hook, commit_msg_file):
    msg = "{}\n\n{}".format("h" * 73, "b" * 101)
    result = run_hook(HOOK, commit_msg_file(msg))
    assert result.returncode != 0
    assert "header-max-length" in result.stderr
    assert "body-max-line-length" in result.stderr


# ── edge cases ────────────────────────────────────────────────


def test_no_body_passes(run_hook, commit_msg_file):
    result = run_hook(HOOK, commit_msg_file("fix: no body"))
    assert result.returncode == 0, result.stderr


def test_comment_lines_are_ignored(run_hook, commit_msg_file):
    msg = "fix: ok\n# This comment is very long " + "x" * 200 + "\n"
    result = run_hook(HOOK, commit_msg_file(msg))
    assert result.returncode == 0, result.stderr


def test_blank_body_lines_pass(run_hook, commit_msg_file):
    msg = "fix: ok\n\n\n\nshort line\n"
    result = run_hook(HOOK, commit_msg_file(msg))
    assert result.returncode == 0, result.stderr


# ── git commit -v ─────────────────────────────────────────────

SCISSORS = "# ------------------------ >8 ------------------------"


def test_diff_below_scissors_line_is_ignored(run_hook, commit_msg_file):
    msg = f"fix: ok\n\nshort body\n{SCISSORS}\n# Do not modify the line above.\n+{'d' * 149}"
    result = run_hook(HOOK, commit_msg_file(msg))
    assert result.returncode == 0, result.stderr


def test_long_body_line_above_scissors_line_still_fails(run_hook, commit_msg_file):
    msg = f"fix: ok\n\n{'b' * 101}\n{SCISSORS}\n+{'d' * 149}"
    result = run_hook(HOOK, commit_msg_file(msg))
    assert result.returncode != 0
    assert result.stderr.count("body-max-line-length") == 1


# ── bytes that are not valid UTF-8 ────────────────────────────


@pytest.mark.parametrize(
    "message, error",
    [
        pytest.param(
            b"fix: ok\n\ncaf\xe9\n" + b"b" * 150 + b"\n",
            "body line 2 is too long",
            id="byte-above-long-body-line",
        ),
        pytest.param(
            b"fix: caf\xe9 " + b"a" * 147 + b"\n",
            "header must not be longer",
            id="byte-in-long-header",
        ),
    ],
)
def test_invalid_utf8_byte_does_not_hide_long_lines(tmp_path, message, error):
    path = tmp_path / "COMMIT_EDITMSG"
    path.write_bytes(message)
    env = isolated_env() | {"LC_ALL": "en_US.UTF-8", "LANG": "en_US.UTF-8"}
    result = subprocess.run(
        ["bash", str(HOOKS_DIR / HOOK), str(path)], env=env, capture_output=True
    )
    stderr = result.stderr.decode(errors="replace")
    assert result.returncode != 0, stderr
    assert error in stderr
