"""Guards renovate.json's custom regexes: each must still find the pins it is there for."""

import json
import re

from conftest import REPO_ROOT, manifest_hook

MANIFEST = ".pre-commit-hooks.yaml"
SELF_CONFIG = ".pre-commit-config.yaml"
TEST_WORKFLOW = ".github/workflows/test.yml"
RELEASE_WORKFLOW = ".github/workflows/release.yml"
SHARED_PRESETS = "github>tobydoescode/renovate-config//presets"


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


def find(pattern: str, text: str) -> str:
    """The first group of `pattern` in `text`, failing with the pattern if there is none."""
    match = re.search(pattern, text, re.M)
    assert match, f"nothing matches {pattern!r}"
    return match.group(1)


def manifest_pin(hook_id: str, separator: str) -> str:
    (requirement,) = json.loads(manifest_hook(hook_id)["additional_dependencies"])
    return requirement.rsplit(separator, 1)[1]


def test_manifest_pins_are_tracked():
    found = captures(MANIFEST)

    assert set(found) == {"yamllint", "markdownlint-cli2", "renovate"}
    assert found["yamllint"]["datasource"] == "pypi"
    assert found["yamllint"]["currentValue"] == manifest_pin("yamllint", "==")
    assert found["markdownlint-cli2"]["datasource"] == "npm"
    assert found["markdownlint-cli2"]["currentValue"] == manifest_pin("markdownlint", "@")
    assert found["renovate"]["datasource"] == "npm"
    assert found["renovate"]["currentValue"] == manifest_pin("renovate-config-validator", "@")


def test_pins_repeated_in_this_repos_own_config_are_tracked_too():
    # .pre-commit-config.yaml repeats manifest pins for the hooks this repo runs on
    # itself. Renovate must bump both files in one PR or the mirror test fails it.
    found = captures(SELF_CONFIG)

    assert set(found) == {"renovate"}
    assert found["renovate"]["datasource"] == "npm"
    assert found["renovate"]["currentValue"] == manifest_pin("renovate-config-validator", "@")


def test_every_manifest_dependency_is_tracked():
    text = (REPO_ROOT / MANIFEST).read_text()
    lists = re.findall(r"^\s*additional_dependencies:(.*)$", text, re.M)
    requirements = [r for value in lists for r in json.loads(value)]
    tracked = {
        f"{dep}{separator}{groups['currentValue']}"
        for dep, groups in captures(MANIFEST).items()
        for separator in ("==", "@")
    }

    assert requirements
    untracked = [r for r in requirements if r not in tracked]
    assert not untracked, f"pins no Renovate custom manager captures: {untracked}"


# The form the shared default preset reads: a comment on the line above a version. The rule
# itself lives in tobydoescode/renovate-config, where it is tested against samples.
ANNOTATION = re.compile(r"#\s*renovate:\s*datasource=(\S+)\s+depName=(\S+)(?:\s+extractVersion=(\S+))?\s*$")


def annotated_versions(path: str) -> dict:
    """Map depName to (datasource, version) for each annotated version line in `path`."""
    lines = (REPO_ROOT / path).read_text().splitlines()
    found = {}
    for above, line in zip(lines, lines[1:]):
        annotation = ANNOTATION.search(above)
        value = re.match(r'\s*\w+:\s*"?([^"\s]+)"?\s*$', line)
        if annotation and value:
            found[annotation[2]] = (annotation[1], value[1])
    return found


def test_ci_linter_versions_are_tracked():
    workflow = (REPO_ROOT / TEST_WORKFLOW).read_text()
    env_vars = {
        "gitleaks/gitleaks": "GITLEAKS_VERSION",
        "hadolint/hadolint": "HADOLINT_VERSION",
        "rhysd/actionlint": "ACTIONLINT_VERSION",
    }

    found = annotated_versions(TEST_WORKFLOW)

    assert set(found) == set(env_vars)
    for dep_name, variable in env_vars.items():
        expected = find(rf'^\s*{variable}: "([^"]+)"$', workflow)
        assert found[dep_name] == ("github-releases", expected), dep_name


def test_annotated_versions_are_read_by_the_shared_preset_only():
    # A copy of the rule here would make Renovate find each version twice.
    descriptions = [manager["description"] for manager in load_config()["customManagers"]]

    assert not [d for d in descriptions if "renovate:" in d]


def test_release_runs_the_shared_workflow_at_a_pinned_release():
    # The semantic-release packages and config live in tobydoescode/pipeline-config.
    # Renovate bumps the tag here; a branch ref would change the release without review.
    workflow = (REPO_ROOT / RELEASE_WORKFLOW).read_text()

    assert re.search(
        r"uses: tobydoescode/pipeline-config/\.github/workflows/semantic-release\.yml@v\d+\.\d+\.\d+$",
        workflow,
        flags=re.MULTILINE,
    )
    assert "npx" not in workflow
    assert not (REPO_ROOT / ".releaserc.json").exists()


def test_every_version_env_var_in_test_workflow_is_annotated():
    lines = (REPO_ROOT / TEST_WORKFLOW).read_text().splitlines()
    versions = [i for i, line in enumerate(lines) if re.match(r"\s*\w+_VERSION:", line)]

    assert versions
    unannotated = [
        lines[i].strip() for i in versions if not lines[i - 1].strip().startswith("# renovate:")
    ]
    assert not unannotated, f"versions without a '# renovate:' line above: {unannotated}"
    # A malformed annotation is still a comment, but the shared rule would read nothing.
    read = annotated_versions(TEST_WORKFLOW)
    assert len(read) == len(versions), f"only read: {sorted(read)}"


def test_config_is_valid_json_with_lockfile_handling():
    config = load_config()

    assert config["lockFileMaintenance"]["enabled"] is True
    assert config["pep621"]["rangeStrategy"] == "update-lockfile"


def test_base_policy_comes_from_the_shared_default_preset():
    # Assignee, patch automerge and the 7/30 day waits live in tobydoescode/renovate-config.
    config = load_config()
    (default,) = [e for e in config["extends"] if e.startswith(f"{SHARED_PRESETS}/default")]

    # Pinned to a release, so a change to the preset arrives here as a PR.
    assert re.fullmatch(rf"{re.escape(SHARED_PRESETS)}/default#v\d+\.\d+\.\d+", default)
    # Not repeated here: a second copy would drift from the shared one.
    assert "assignees" not in config
    assert not [r for r in config["packageRules"] if "matchUpdateTypes" in r]


def test_shared_python_preset_is_not_extended():
    # That preset tracks requires-python so it follows .python-version. Here
    # requires-python is the oldest Python a consumer can install the hooks with, and
    # must not be raised to the Python this repo develops on.
    assert not [e for e in load_config()["extends"] if e.startswith(f"{SHARED_PRESETS}/python")]


def test_manifest_pin_updates_are_not_automerged():
    # Merging a manifest pin bump publishes a release to consumers.
    rules = load_config()["packageRules"]
    (manifest,) = [r for r in rules if r.get("matchFileNames") == [MANIFEST, SELF_CONFIG]]

    assert manifest.get("automerge") is False
    assert manifest["semanticCommitType"] == "fix"
    # The shared preset automerges patch updates. Renovate applies this repo's rules
    # after a preset's, and later rules win, so no rule here may turn automerge back on.
    assert not [r for r in rules if r.get("automerge") is True]


def test_python_version_files_are_grouped_by_dep_name():
    # Group by depName, not packageName: Renovate's asdf manager calls the dependency
    # `python` but its package `python/cpython`, so a packageName match left .tool-versions
    # out of the group and it got a PR of its own.
    (rule,) = [r for r in load_config()["packageRules"] if r.get("groupName") == "python version"]

    assert set(rule["matchManagers"]) == {"pyenv", "asdf"}
    assert rule["matchDepNames"] == ["python"]
    assert "matchPackageNames" not in rule


def test_python_version_files_agree():
    # The two files are bumped from different datasources, so one can run ahead of the
    # other. Fail the grouped PR rather than merge a mismatch.
    pyenv = (REPO_ROOT / ".python-version").read_text().strip()
    asdf = find(r"^python\s+(\S+)", (REPO_ROOT / ".tool-versions").read_text())

    assert pyenv == asdf


def test_manifest_pins_move_together_once_a_month():
    # Each merged manifest pin bump cuts a release. One grouped PR a month keeps that to
    # one release a month, however often the pinned tools (renovate above all) publish.
    rules = load_config()["packageRules"]
    (manifest,) = [r for r in rules if r.get("matchFileNames") == [MANIFEST, SELF_CONFIG]]

    assert manifest["groupName"] == "hook tool pins"
    assert manifest["schedule"] == ["on the first day of the month"]
    # A rule for one pinned tool would let it leave the group's PR or its schedule.
    assert not [r for r in rules if r is not manifest and ("schedule" in r or r.get("matchPackageNames"))]