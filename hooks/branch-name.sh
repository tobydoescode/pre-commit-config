#!/usr/bin/env bash
# pre-push — reject the push if the remote branch name does not follow
# the GitLab naming convention, before the push leaves your machine.
#
# GitLab's server-side push rule enforces:
#   ^(feat|fix|build|docs|style|refactor|perf|test|chore|ci|revert)/[A-Za-z0-9._-]+$
#
# This hook reads the pre-push stdin and checks each target ref.
set -euo pipefail

pattern='^(feat|fix|build|docs|style|refactor|perf|test|chore|ci|revert)/[A-Za-z0-9._-]+$'

zero='0000000000000000000000000000000000000000'
fail=0

while read -r local_ref local_sha remote_ref remote_sha; do
  [ "$local_sha" = "$zero" ] && continue  # branch deletion

  branch="${remote_ref#refs/heads/}"

  if ! printf '%s' "$branch" | grep -Eq "$pattern"; then
    printf '✖ branch name does not follow the pattern: %s\n' "$branch" >&2
    fail=1
  fi
done

if [ "$fail" -ne 0 ]; then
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
EOF
  exit 1
fi
exit 0
