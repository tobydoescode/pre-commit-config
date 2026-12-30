"""Tests for the yamllint hook's manifest entry.

The hook is `language: python`: pre-commit pip-installs the pinned yamllint into its
own environment, so there is no script here to execute. These tests pin down the
manifest fields that decide what runs and when.
"""

import re

from conftest import manifest_hook


def test_runs_pinned_yamllint_in_a_pre_commit_python_env():
    hook = manifest_hook("yamllint")
    assert hook["language"] == "python"
    assert hook["entry"] == "yamllint"
    # Exactly one dependency, pinned with == so every machine runs the same version.
    assert re.fullmatch(r'\["yamllint==\d+\.\d+\.\d+"\]', hook["additional_dependencies"])


def test_only_runs_on_yaml_files():
    assert manifest_hook("yamllint")["types"] == "[yaml]"


def test_leaves_failure_policy_to_the_consumer_config():
    # No --strict: warning-level rules in a repo's .yamllint config must stay warnings.
    assert "strict" not in manifest_hook("yamllint").get("args", "")
