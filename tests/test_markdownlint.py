"""Tests for the markdownlint hook's manifest entry.

The hook is `language: node`: pre-commit npm-installs the pinned markdownlint-cli2
into its own environment, so there is no script here to execute. These tests pin down
the manifest fields that decide what runs, plus the package.json pre-commit needs.
"""

import json
import re

from conftest import REPO_ROOT, manifest_hook


def test_runs_pinned_markdownlint_cli2_in_a_pre_commit_node_env():
    hook = manifest_hook("markdownlint")
    assert hook["language"] == "node"
    assert hook["entry"] == "markdownlint-cli2"
    # Exactly one dependency, pinned to an exact version so every machine runs the same one.
    assert re.fullmatch(r'\["markdownlint-cli2@\d+\.\d+\.\d+"\]', hook["additional_dependencies"])


def test_only_runs_on_markdown_files():
    assert manifest_hook("markdownlint")["types"] == "[markdown]"


def test_repo_is_npm_packable_without_dependencies():
    # pre-commit runs `npm pack` on a hook repo that has node hooks; it must not pull
    # anything in itself - the tool comes only from additional_dependencies.
    package = json.loads((REPO_ROOT / "package.json").read_text())
    assert package["private"] is True
    assert {"name", "version"} <= package.keys()
    assert not package.get("dependencies") and not package.get("devDependencies")
