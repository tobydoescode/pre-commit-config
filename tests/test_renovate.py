"""Guards renovate.json's custom regexes: each must still find the pins it is there for."""

import json
import re

from conftest import REPO_ROOT, manifest_hook

MANIFEST = ".pre-commit-hooks.yaml"
TEST_WORKFLOW = ".github/workflows/test.yml"
RELEASE_WORKFLOW = ".github/workflows/release.yml"


def load_config() -> dict:
    return json.loads((REPO_ROOT / "renovate.json").read_text())


def captures(path: str) -> dict:
    """Map depName to the named groups every custom manager captures from `path`."""
    text = (REPO_ROOT / path).read_text()
    found = {}
    for manager in load_config()["customManagers"]:
        # File patterns are written as /regex/.
        if not any(re.search(p[1:-1], path) for p in manager["managerFilePatterns"]):
            continue
        for pattern in manager["matchStrings"]:
            # Renovate uses JavaScript named groups; Python spells them (?P<name>.
            for match in re.finditer(re.sub(r"\(\?<(?=[A-Za-z])", "(?P<", pattern), text):
                groups = match.groupdict()
                groups.setdefault("datasource", manager.get("datasourceTemplate"))
                assert groups["depName"] not in found, f"captured twice: {groups['depName']}"
                found[groups["depName"]] = groups
    return found


def manifest_pin(hook_id: str, separator: str) -> str:
    (requirement,) = json.loads(manifest_hook(hook_id)["additional_dependencies"])
    return requirement.rsplit(separator, 1)[1]


def test_manifest_pins_are_tracked():
    found = captures(MANIFEST)

    assert set(found) == {"yamllint", "markdownlint-cli2"}
    assert found["yamllint"]["datasource"] == "pypi"
    assert found["yamllint"]["currentValue"] == manifest_pin("yamllint", "==")
    assert found["markdownlint-cli2"]["datasource"] == "npm"
    assert found["markdownlint-cli2"]["currentValue"] == manifest_pin("markdownlint", "@")


def test_ci_linter_versions_are_tracked():
    workflow = (REPO_ROOT / TEST_WORKFLOW).read_text()
    env_vars = {
        "gitleaks/gitleaks": "GITLEAKS_VERSION",
        "hadolint/hadolint": "HADOLINT_VERSION",
        "rhysd/actionlint": "ACTIONLINT_VERSION",
    }

    found = captures(TEST_WORKFLOW)

    assert set(found) == set(env_vars)
    for dep_name, variable in env_vars.items():
        expected = re.search(rf'^\s*{variable}: "([^"]+)"$', workflow, re.M).group(1)
        assert found[dep_name]["datasource"] == "github-releases", dep_name
        assert found[dep_name]["currentValue"] == expected, dep_name


def test_release_npx_packages_are_tracked():
    workflow = (REPO_ROOT / RELEASE_WORKFLOW).read_text()

    found = captures(RELEASE_WORKFLOW)

    assert set(found) == {"semantic-release", "conventional-changelog-conventionalcommits"}
    for dep_name, groups in found.items():
        expected = re.search(rf"\s-p {re.escape(dep_name)}@(\S+)", workflow).group(1)
        assert groups["datasource"] == "npm", dep_name
        assert groups["currentValue"] == expected, dep_name


def test_every_version_env_var_in_test_workflow_is_annotated():
    lines = (REPO_ROOT / TEST_WORKFLOW).read_text().splitlines()
    versions = [i for i, line in enumerate(lines) if re.match(r"\s*\w+_VERSION:", line)]

    assert versions
    unannotated = [
        lines[i].strip() for i in versions if not lines[i - 1].strip().startswith("# renovate:")
    ]
    assert not unannotated, f"versions without a '# renovate:' line above: {unannotated}"


def test_config_is_valid_json_with_lockfile_handling():
    config = load_config()

    assert config["lockFileMaintenance"]["enabled"] is True
    assert config["pep621"]["rangeStrategy"] == "update-lockfile"


def test_manifest_pin_updates_are_not_automerged():
    # Merging a manifest pin bump publishes a release to consumers.
    rules = load_config()["packageRules"]
    (manifest,) = [i for i, r in enumerate(rules) if r.get("matchFileNames") == [MANIFEST]]
    (patch,) = [
        i
        for i, r in enumerate(rules)
        if "patch" in r.get("matchUpdateTypes", []) and r.get("automerge") is True
    ]

    assert rules[manifest].get("automerge") is False
    assert rules[manifest]["semanticCommitType"] == "fix"
    # Later rules override earlier ones.
    assert manifest > patch
