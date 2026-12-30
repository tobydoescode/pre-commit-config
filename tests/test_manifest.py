"""Checks that apply to every hook in .pre-commit-hooks.yaml."""

import re

from conftest import REPO_ROOT, manifest_hook

HOOK_IDS = re.findall(r"^- id: (\S+)", (REPO_ROOT / ".pre-commit-hooks.yaml").read_text(), re.M)


def test_manifest_has_hooks():
    assert HOOK_IDS


def test_every_hook_declares_its_stages():
    # A hook without `stages` runs at EVERY installed hook type, so with
    # default_install_hook_types [pre-commit, commit-msg, ...] a check like gitleaks
    # would run once per stage on every commit. Declaring stages keeps it to one.
    missing = [hook_id for hook_id in HOOK_IDS if "stages" not in manifest_hook(hook_id)]
    assert not missing, f"hooks without stages: {missing}"


def test_pre_push_hooks_always_run_without_filenames():
    # Without `always_run`, pre-commit skips a hook when the pushed range changes no
    # files; with filenames it may run the script once per batch.
    pre_push = [h for h in HOOK_IDS if manifest_hook(h).get("stages") == "[pre-push]"]
    assert sorted(pre_push) == ["branch-name", "commit-msg-history", "commit-msg-lint-history"]
    for hook_id in pre_push:
        hook = manifest_hook(hook_id)
        assert hook.get("always_run") == "true", hook_id
        assert hook.get("pass_filenames") == "false", hook_id
