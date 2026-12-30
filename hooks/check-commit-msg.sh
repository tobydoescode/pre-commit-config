#!/usr/bin/env bash
#
# Validates the commit message against the Conventional Commits format.
# pre-commit passes the path to the commit-message file as the first argument
# when a hook runs at the `commit-msg` stage.
set -euo pipefail

msg_file="$1"

# Read the first non-comment, non-empty line (the subject line).
subject="$(grep -v '^#' "$msg_file" | sed '/^[[:space:]]*$/d' | head -n1 || true)"

pattern='^(Merge.*|Revert.*|((feat|fix|build|docs|style|refactor|perf|test|chore|ci|revert)(\([a-z0-9._-]+\))?(!)?: [a-z0-9].{0,69}))$'

if [[ "$subject" =~ $pattern ]]; then
  exit 0
fi

cat >&2 <<EOF
✖ Commit message does not follow the Conventional Commits format.

  Got:
    $subject

  Expected one of:
    <type>(<optional scope>): <subject>
    Merge ...
    Revert ...

  Allowed types:
    feat, fix, build, docs, style, refactor, perf, test, chore, ci, revert

  Rules:
    - optional scope in parentheses, lowercase: [a-z0-9._-]
    - optional '!' before the colon to mark a breaking change
    - subject starts with [a-z0-9] and is at most 70 characters

  Examples:
    feat(auth): add token refresh endpoint
    fix: handle empty response body
    refactor(api)!: drop deprecated v1 routes
EOF

exit 1
