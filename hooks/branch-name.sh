#!/usr/bin/env bash
# pre-push — reject the push if the remote branch name does not follow
# the naming convention, before the push leaves your machine.
#
# Branch names must match:
#   ^(feat|fix|build|docs|style|refactor|perf|test|chore|ci|revert)/[A-Za-z0-9._-]+$
# `main` and `master` are always allowed.
#
# Runs under pre-commit, which describes the push in environment variables:
# PRE_COMMIT_REMOTE_BRANCH is the full remote ref. Nothing is read from stdin.
# Refs that are not branches (tags) are not checked.
set -euo pipefail

pattern='^(feat|fix|build|docs|style|refactor|perf|test|chore|ci|revert)/[A-Za-z0-9._-]+$'

ref="${PRE_COMMIT_REMOTE_BRANCH:-}"
case "$ref" in
  refs/heads/main | refs/heads/master) exit 0 ;;
  refs/heads/*) ;;
  *) exit 0 ;;  # nothing being pushed, or not a branch
esac

branch="${ref#refs/heads/}"

if ! printf '%s' "$branch" | grep -Eq "$pattern"; then
  printf '✖ branch name does not follow the pattern: %s\n' "$branch" >&2
  cat >&2 <<'EOF'

Branch names must match:
  <type>/<description>

Allowed types:
  feat, fix, build, docs, style, refactor, perf, test, chore, ci, revert

Description:
  [A-Za-z0-9._-]+

Examples:
  feat/add-auth
  fix/login-bug
  chore/bump-deps

`main` and `master` are always allowed.
EOF
  exit 1
fi
exit 0
