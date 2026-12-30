"""Tests for hooks/check-commit-msg.sh (the commit-msg hook)."""

import pytest

HOOK = "check-commit-msg.sh"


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
def test_valid_messages(run_hook, commit_msg_file, message):
    result = run_hook(HOOK, commit_msg_file(message))
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    "message",
    [
        pytest.param("wip: messing about", id="bad-type"),
        pytest.param("feat: Add thing", id="uppercase-subject"),
        pytest.param("feat add thing", id="no-colon"),
        pytest.param("feat: " + "a" * 71, id="subject-too-long"),
    ],
)
def test_invalid_messages(run_hook, commit_msg_file, message):
    result = run_hook(HOOK, commit_msg_file(message))
    assert result.returncode != 0
