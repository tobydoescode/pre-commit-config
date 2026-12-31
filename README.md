# pre-commit-config

A collection of [pre-commit](https://pre-commit.com/) hooks.

## Available hooks

| id             | stage        | description                                                                                          |
| -------------- | ------------ | ---------------------------------------------------------------------------------------------------- |
| `terraform-fmt`  | `pre-commit` | Runs `terraform fmt` recursively and fails if any file is not canonically formatted.                 |
| `terragrunt-fmt` | `pre-commit` | Runs `terragrunt hcl fmt --check --diff` and fails if any HCL file is not canonically formatted.     |
| `actionlint`     | `pre-commit` | Lints staged GitHub Actions workflow files with [actionlint](https://github.com/rhysd/actionlint). Uses the locally installed binary, so nothing is downloaded. |
| `gitleaks`       | `pre-commit` | Scans staged changes for hardcoded secrets with [gitleaks](https://github.com/gitleaks/gitleaks); findings are redacted in the output. Uses the locally installed binary, so nothing is downloaded. |
| `yamllint`       | `pre-commit` | Lints staged YAML files with [yamllint](https://yamllint.readthedocs.io/) using the repo's own `.yamllint` config. Errors fail the commit; warnings are reported only. |
| `markdownlint`   | `pre-commit` | Lints staged Markdown files with [markdownlint-cli2](https://github.com/DavidAnson/markdownlint-cli2) using the repo's own `.markdownlint.*` config. Needs Node 22+. |
| `renovate-config-validator` | `pre-commit` | Validates staged [Renovate](https://docs.renovatebot.com/) config files (`renovate.json`, `.renovaterc`, ...) with Renovate's own [config validator](https://docs.renovatebot.com/config-validation/), strictly. pre-commit downloads Node and installs Renovate itself; the first run is slow. |
| `hadolint`       | `pre-commit` | Lints staged Dockerfiles with [hadolint](https://github.com/hadolint/hadolint). Uses the locally installed binary, so nothing is downloaded. |
| `shellcheck`     | `pre-commit` | Lints staged shell scripts with [ShellCheck](https://www.shellcheck.net/). Uses the locally installed binary, so nothing is downloaded. |
| `commit-msg`     | `commit-msg` | Enforces the [Conventional Commits](https://www.conventionalcommits.org/) format (allows `Merge`/`Revert`). |
| `commit-msg-history` | `pre-push` | Flags commits in the push range whose subject does not follow the Conventional Commits format; commit bodies are allowed. |
| `commit-msg-lint` | `commit-msg` | Checks header length (≤72) and body line length (≤100) on each commit message. |
| `commit-msg-lint-history` | `pre-push` | Checks header length (≤72) and body line length (≤100) across all commits in the push range. |
| `branch-name` | `pre-push` | Validates the branch name follows the `<type>/<description>` pattern before pushing. `main` and `master` are always allowed; tags are ignored. |
| `pip-compile`    | `pre-commit` | Runs `uv pip compile` to regenerate `requirements.txt` from `requirements.in` when either changes. |
| `uv-lock`        | `pre-commit` | Runs `uv lock` when `pyproject.toml`/`uv.toml`/`uv.lock` change, keeping the lockfile in sync. |
| `uv-export`      | `pre-commit` | Runs `uv export` to regenerate `requirements.txt` (frozen) whenever `uv.lock` changes. |
| `uv-sync`        | `post-checkout`, `post-merge`, `post-rewrite` | Runs `uv sync --locked` after checkout/pull/rebase so the environment matches the lockfile. |
| `uv-audit`       | `pre-commit` | Runs `uv audit` on the project dependencies when `pyproject.toml`/`uv.toml`/`uv.lock` change. **Note: `uv audit` is an experimental uv command and may change without warning; the hook passes `--preview-features audit-command`.** |

## Usage

Add this repo to a project's `.pre-commit-config.yaml` and select the hooks you want by `id`:

```yaml
---
default_install_hook_types:
  - pre-commit
  - commit-msg
  - pre-push
  - post-checkout
  - post-merge
  - post-rewrite

repos:
  - repo: https://github.com/tobydoescode/pre-commit-config
    rev: v0.1.0   # pin to a release tag; see Releases below
    hooks:
      - id: terraform-fmt
      - id: terragrunt-fmt
      - id: actionlint
      - id: gitleaks
      - id: yamllint
      - id: markdownlint
      - id: renovate-config-validator
      - id: commit-msg
      - id: commit-msg-history
      - id: commit-msg-lint
      - id: commit-msg-lint-history
      - id: branch-name
      - id: uv-lock
      - id: uv-export
      - id: uv-sync
      - id: uv-audit
      - id: pip-compile
        args: [requirements.in, -o, requirements.txt]   # required
```

Then install the hooks:

```bash
pre-commit install
```

The `default_install_hook_types` line is what makes a plain `pre-commit install`
wire up every stage these hooks use. `commit-msg`/`commit-msg-lint` run at the
`commit-msg` stage; `commit-msg-history`, `commit-msg-lint-history` and
`branch-name` at `pre-push`; `uv-sync` at `post-checkout`/`post-merge`/`post-rewrite`;
the rest at `pre-commit`. Without listing those stages here, the corresponding hooks
silently never run.

`branch-name` always allows `main` and `master`, and ignores tags.

`commit-msg-history`, `commit-msg-lint-history` and `branch-name` only work when run by
pre-commit: they learn what is being pushed from its `PRE_COMMIT_*` environment variables
and read nothing from stdin, so calling the scripts directly from a git `pre-push` hook
checks nothing. pre-commit reports only the first ref of a multi-ref push, so
`git push origin a b` checks only one of them. pre-commit also runs no hooks for a push that
carries no new commits (so `git checkout -b bad-name && git push origin bad-name` is not
checked), and `pre-commit run --hook-stage pre-push` outside a push reports Passed having
checked nothing.

`commit-msg-history` and `commit-msg-lint-history` skip commits the target remote already
has (as of your last fetch), so rebasing on or merging from `main` does not re-check what is
already published there.

Only select the uv hooks you actually want — `uv-lock`, `uv-export`, and
`pip-compile` serve different lockfile/requirements workflows and are not usually
all needed together.

`pip-compile` has no default arguments and `uv pip compile` fails without any, so you must
supply `args` naming your input and output files, as in the example above.

### Requirements

The Terraform/actionlint/gitleaks/commit hooks use `language: system`/`script`, so the consuming
machine must already have the underlying tools available on `PATH`:

- `terraform-fmt` requires `terraform`.
- `terragrunt-fmt` requires `terragrunt`.
- `actionlint` requires `actionlint`, e.g. `brew install actionlint`. It runs on files in
  `.github/workflows/`, and also checks `run:` scripts with ShellCheck when `shellcheck`
  is on `PATH`.
- `gitleaks` requires `gitleaks` v8.19 or later (for the `gitleaks git` command), e.g.
  `brew install gitleaks`. Unlike the upstream gitleaks hook (`language: golang`), it does
  not download and build gitleaks from GitHub. It uses the repo's `.gitleaks.toml` and
  `.gitleaksignore` if present, otherwise gitleaks' built-in rules.
- `commit-msg` requires `bash`.
- `commit-msg-history` requires `bash` and `git`.
- `commit-msg-lint` requires `bash`.
- `commit-msg-lint-history` requires `bash` and `git`.
- `branch-name` requires `bash`.

The `language: python` hooks (`yamllint` and the uv hooks) need Python 3.10 or later,
because pre-commit pip-installs this repo into each hook's environment.

The uv hooks (`uv-lock`, `uv-export`, `uv-sync`, `uv-audit`, `pip-compile`) use
`language: python` but do not declare `uv` as a dependency of the hook environment, so
`uv` must be on `PATH` (e.g. `brew install uv`). Notes:

- `uv-lock` rewrites `uv.lock` in the working tree when it drifts from `pyproject.toml`.
  If the lockfile changes, pre-commit fails the commit so you can `git add uv.lock`
  and commit again; if nothing changes, the commit proceeds.
- `uv-audit` runs the **experimental** `uv audit` command (passed
  `--preview-features audit-command`); its behaviour may change without warning
  across uv releases.
- `uv-sync` runs at `post-checkout`/`post-merge`/`post-rewrite`, so those hook types
  must be installed (see the `default_install_hook_types` list above).

`yamllint` also uses `language: python`: pre-commit pip-installs the pinned yamllint
into its own environment (from your configured pip index), so nothing needs installing
by hand. The environment is built once, on the first run after installing or bumping
`rev`, and reused after that. Notes:

- It reads the consuming repo's `.yamllint`, `.yamllint.yml` or `.yamllint.yaml`; without
  one, yamllint's default (strict) config applies.
- Only errors fail the commit. To fail on warnings too, add `args: [--strict]` under the
  hook in your `.pre-commit-config.yaml`.

`markdownlint` uses `language: node`: pre-commit npm-installs the pinned
markdownlint-cli2 into its own environment and runs it with your system Node, so Node 22
or later must be on `PATH` (e.g. `brew install node`). Notes:

- Packages come from whatever npm registry your machine is configured for (`~/.npmrc` or
  `npm_config_registry`); with no configuration that is the public `registry.npmjs.org`.
- It reads the consuming repo's `.markdownlint.jsonc/.json/.yaml/.yml` or
  `.markdownlint-cli2.*` config; without one, markdownlint's default rules (all enabled)
  apply.
- This repo has a `package.json` only because pre-commit runs `npm pack` on a hook repo
  that provides node hooks. It has no dependencies of its own.

`renovate-config-validator` also uses `language: node`, but with `language_version: lts`:
Renovate needs a newer Node than many machines have (24.22 or 26.13 and later), so pre-commit
downloads the current Node LTS for this hook instead of using the one on `PATH`. Notes:

- The environment is large (about 700 MB for Renovate and its dependencies) and takes
  around half a minute to build on the first run. After that a run takes about a second,
  and the hook only runs when a Renovate config file is staged.
- It checks `renovate.json`, `renovate.json5`, `renovate.jsonc` and `.renovaterc`
  (`.json`/`.json5`) anywhere in the repo, including under `.github/` and `.gitlab/`. Config
  inside `package.json` is not checked.
- It runs `renovate-config-validator --strict --no-global`: files are validated as
  repository config, and warnings or config that needs migrating fail the commit as well as
  errors.
- The pinned Renovate decides which options count as valid. If the Renovate that runs on
  your repositories is much newer or older, an option it accepts may be rejected here, or
  the other way round.

`hadolint` and `shellcheck` use `language: system`, like `gitleaks`: they run the binary on
your `PATH`, so install them first (e.g. `brew install hadolint shellcheck`). Notes:

- `hadolint` runs on files pre-commit identifies as Dockerfiles (`Dockerfile`, `*.Dockerfile`);
  it reads the consuming repo's `.hadolint.yaml` if present.
- `shellcheck` runs on files pre-commit identifies as shell (by extension or shebang); it reads
  the consuming repo's `.shellcheckrc` if present.
- Neither pins a version: the one on `PATH` runs, so CI images and laptops should install a
  comparable release.

## The `commit-msg` format

The subject line must match one of:

- `Merge ...`
- `Revert ...`
- `<type>(<optional scope>)<optional !>: <subject>`

Where:

- **type** is one of: `feat`, `fix`, `build`, `docs`, `style`, `refactor`, `perf`, `test`, `chore`, `ci`, `revert`
- **scope** is optional, in parentheses, lowercase `[a-z0-9._-]`
- **`!`** optionally marks a breaking change
- **subject** starts with `[a-z0-9]` and is at most 70 characters

Examples:

```
feat(auth): add token refresh endpoint
fix: handle empty response body
refactor(api)!: drop deprecated v1 routes
```

`commit-msg` applies this to the message being committed; `commit-msg-history` applies it
to the subject of each commit being pushed, and allows any body.

## Layout

```
pre-commit-config/
├── .github/workflows/
│   ├── release.yml          # on push to main: test, then the shared release workflow
│   └── test.yml             # on pull requests: make test
├── .gitignore
├── .pre-commit-config.yaml  # hooks this repo runs on itself
├── .pre-commit-hooks.yaml   # manifest: the hooks this repo offers
├── .python-version          # Python version used by uv
├── .tool-versions           # Python version for asdf/mise
├── Makefile                 # local test runner (make test)
├── README.md
├── package.json             # lets pre-commit `npm pack` this repo for node hooks
├── pyproject.toml           # pytest config + dev dependencies
├── renovate.json            # dependency update config
├── uv.lock                  # locked dev dependencies
├── hooks/                   # hook implementations
│   ├── branch-name.sh
│   ├── check-commit-msg.sh
│   ├── commit-msg-history.sh
│   ├── commit-msg-lint-history.sh
│   └── commit-msg-lint.sh
└── tests/                   # pytest suite
    ├── conftest.py          # shared fixtures and helpers
    ├── test_actionlint.py   # runs the manifest entry; skipped if actionlint is absent
    ├── test_branch_name.py
    ├── test_check_commit_msg.py
    ├── test_commit_msg_history.py
    ├── test_commit_msg_lint.py
    ├── test_commit_msg_lint_history.py
    ├── test_gitleaks.py     # runs the manifest entry; skipped if gitleaks is absent
    ├── test_hadolint.py     # runs the manifest entry; skipped if hadolint is absent
    ├── test_manifest.py     # checks every hook (e.g. each declares its stages)
    ├── test_markdownlint.py # checks the manifest entry (pinned, markdown-only, node)
    ├── test_renovate_config_validator.py # checks the manifest entry (pinned, strict, file filter)
    ├── test_pre_push_e2e.py # real `git push` through pre-commit for the pre-push hooks
    ├── test_renovate.py     # checks renovate.json still finds the version pins
    ├── test_shellcheck.py   # runs the manifest entry; skipped if shellcheck is absent
    └── test_yamllint.py     # checks the manifest entry (pinned, yaml-only, not --strict)
```

## Releases

Releases are cut automatically by the `release` GitHub Actions workflow - tags are created
by the workflow, never by hand. The release job is the shared `semantic-release` workflow from
[tobydoescode/pipeline-config](https://github.com/tobydoescode/pipeline-config), pinned to a
release, which also supplies the semantic-release config. On every push to `main`,
[semantic-release](https://semantic-release.gitbook.io/) reads the Conventional Commit
messages since the last tag and, if any warrant it, tags a new version and creates a
GitHub Release with generated notes:

- `fix:` or `perf:` → patch (`v0.1.0` → `v0.1.1`), as is reverting an already released
  commit with `git revert` (keep its `This reverts commit <hash>.` line)
- `feat:` → minor (`v0.1.0` → `v0.2.0`)
- a `!` after the type/scope or a `BREAKING CHANGE:` footer → major (`v0.1.0` → `v1.0.0`)
- `docs:`, `style:`, `refactor:`, `test:`, `build:`, `ci:`, `chore:` → no release, unless
  marked as breaking

The test job must pass before the release runs. Consumers pin `rev` to a tag and move to a
new one with `pre-commit autoupdate`. pre-commit caches each `rev`, so a tag must never be
moved once published.

Versions start at `v0.1.0`. semantic-release would otherwise open at `v1.0.0`, so the
initial commit carries a hand-made `v0.0.0` tag for it to count from - the one tag not
created by the workflow. semantic-release has no special rule for `0.x`: the first breaking
change releases `v1.0.0`.

## Dependency updates

[`renovate.json`](renovate.json) configures [Renovate](https://docs.renovatebot.com/) to open
update PRs for the GitHub Actions refs, the Python dev dependencies and `uv.lock` (refreshed
weekly too), the Python version files, the tools pinned in `.pre-commit-hooks.yaml`, the linter
versions CI downloads and the pinned release of the shared release workflow.

The base policy is not written here. It comes from the shared `default` preset in
[tobydoescode/renovate-config](https://github.com/tobydoescode/renovate-config), pinned to a
release: PRs are assigned to the owner, patch updates automerge, and minor and major updates
wait for review. Each of those also waits a set time after its release; the preset's README
gives the current figures.

Releases of the owner's own shared repositories are the exception. Here that means the preset
itself and the shared release workflow from
[tobydoescode/pipeline-config](https://github.com/tobydoescode/pipeline-config). Renovate
raises a PR when either has a new release and merges it itself, with no wait, unless the
release is a major one. Those bumps are committed as `chore` and `ci`, as are all GitHub
Actions updates, so they never cut a release here.

The shared `python` preset is deliberately not used: it tracks `requires-python`, which in
this repo is the oldest Python a consumer can install the hooks with, not the Python it is
developed on.

On top of that, patch updates to the manifest's pins do not automerge. Bumps to
the manifest's pins are committed as `fix(deps)`, so they cut a patch release. They are never
automerged, because merging one publishes a release to consumers. The weekly lock-file refresh
is not subject to the release-age waits (Renovate cannot enforce a release age on lock-file
maintenance) and is never automerged.

All the manifest's pins share one PR, "hook tool pins", raised on the first day of each month.
Each merged pin bump cuts a release, and `renovate` alone publishes several times a day, so
grouping keeps it to one release a month. Major updates still get a PR of their own. To take an
update sooner, tick its checkbox on the Dependency Dashboard. `.pre-commit-config.yaml` repeats
the manifest's pins for the hooks this repo runs on itself, and Renovate bumps both files
together.

The config only takes effect once Renovate is enabled for the repository.

## Development

Tests are written with [pytest](https://docs.pytest.org/) and run via [uv](https://docs.astral.sh/uv/):

```bash
make test        # or: uv run --locked pytest
```

CI also runs the hooks this repo uses on itself (`pre-commit run --all-files`): actionlint on
the workflows and `renovate-config-validator` on `renovate.json`. Those are declared in
`.pre-commit-config.yaml` as `repo: local`, repeating the manifest's fields; a test fails if
the two drift apart.

Adding a new hook:

1. Add the implementation under `hooks/`.
2. Declare it in `.pre-commit-hooks.yaml`, including `stages:` - a hook without one runs
   at every installed hook type, i.e. several times per commit.
3. Add a `tests/test_<hook>.py` module reusing the fixtures in `tests/conftest.py`.
