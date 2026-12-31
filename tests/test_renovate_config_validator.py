"""Tests for the renovate-config-validator hook's manifest entry.

Like markdownlint, the hook is `language: node`: pre-commit npm-installs the pinned
renovate package into its own environment, so there is no script here to execute.
These tests pin down the manifest fields that decide what runs and on which files. The
validator itself runs in CI, where this repo's own hooks check renovate.json.
"""

import re

import pytest

from conftest import manifest_hook

HOOK = "renovate-config-validator"
FILES = re.compile(manifest_hook(HOOK)["files"])


def test_runs_pinned_renovate_validator_in_a_pre_commit_node_env():
    hook = manifest_hook(HOOK)
    assert hook["language"] == "node"
    # renovate needs a newer Node than many machines have, so pre-commit fetches the LTS.
    assert hook["language_version"] == "lts"
    assert hook["stages"] == "[pre-commit]"
    # Exactly one dependency, pinned to an exact version so every machine runs the same one.
    assert re.fullmatch(r'\["renovate@\d+\.\d+\.\d+"\]', hook["additional_dependencies"])


def test_validates_strictly_as_repository_config():
    # Without --no-global the validator treats named files as self-hosted global config,
    # which accepts more. --strict also fails on warnings and on config needing migration.
    assert manifest_hook(HOOK)["entry"] == "renovate-config-validator --strict --no-global"


@pytest.mark.parametrize(
    "path",
    [
        "renovate.json",
        "renovate.json5",
        "renovate.jsonc",
        ".github/renovate.json",
        ".gitlab/renovate.json5",
        ".renovaterc",
        ".renovaterc.json",
        ".renovaterc.json5",
        "services/api/renovate.json",
    ],
)
def test_files_filter_matches_renovate_configs(path):
    assert FILES.search(path)


@pytest.mark.parametrize(
    "path",
    [
        "package.json",
        "renovate.yaml",
        "docs/renovate.md",
        "my-renovate.json",
        "renovate.json.bak",
        ".renovaterc.yaml",
        "tests/test_renovate.py",
    ],
)
def test_files_filter_ignores_everything_else(path):
    assert not FILES.search(path)
