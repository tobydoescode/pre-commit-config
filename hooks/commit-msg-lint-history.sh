#!/usr/bin/env bash
# pre-push — flag commits whose header or body lines exceed length limits,
# before the push leaves your machine.
#
# It walks the commits being pushed and checks:
#   - header (subject) must not exceed 72 characters
#   - body lines must not exceed 100 characters
#
# Reports every offender with its short hash and the violation, then
# aborts the push.
#
# Runs under pre-commit, which describes the push in environment variables:
# the commits are PRE_COMMIT_FROM_REF..PRE_COMMIT_TO_REF when both are set,
# otherwise those on PRE_COMMIT_LOCAL_BRANCH. Either way, commits already on
# PRE_COMMIT_REMOTE_NAME (as of the last fetch) are skipped; without a remote
# name, only the second form skips commits, those on any remote. Nothing is
# read from stdin.
set -euo pipefail

HEADER_MAX=72
BODY_LINE_MAX=100

# Commits the target remote already has are not being published by this push.
remote="${PRE_COMMIT_REMOTE_NAME:-}"

if [ -n "${PRE_COMMIT_FROM_REF:-}" ] && [ -n "${PRE_COMMIT_TO_REF:-}" ]; then
  # After a rebase or a merge from main, the range also holds main's commits.
  range="$PRE_COMMIT_FROM_REF..$PRE_COMMIT_TO_REF"
  if [ -n "$remote" ]; then
    commits="$(git rev-list "$range" --not --remotes="$remote")"
  else
    commits="$(git rev-list "$range")"
  fi
elif [ -n "${PRE_COMMIT_LOCAL_BRANCH:-}" ]; then
  # No range: a whole new history is being pushed.
  commits="$(git rev-list "$PRE_COMMIT_LOCAL_BRANCH" --not --remotes${remote:+="$remote"})"
else
  exit 0  # nothing is being pushed
fi

fail=0

for c in $commits; do
  short="$(git rev-parse --short "$c")"
  subj="$(git log -1 --pretty=format:'%s' "$c")"
  body="$(git log -1 --pretty=format:'%b' "$c")"

  subj_len=${#subj}
  if [ "$subj_len" -gt "$HEADER_MAX" ]; then
    printf '✖ %s  header too long: %d/%d  %s\n' "$short" "$subj_len" "$HEADER_MAX" "$subj" >&2
    fail=1
  fi

  if [ -n "$body" ]; then
    line_num=0
    while IFS= read -r line; do
      line_num=$((line_num + 1))
      line_len=${#line}
      if [ "$line_len" -gt "$BODY_LINE_MAX" ]; then
        printf '✖ %s  body line %d too long: %d/%d\n' "$short" "$line_num" "$line_len" "$BODY_LINE_MAX" >&2
        fail=1
      fi
    done <<< "$body"
  fi
done

if [ "$fail" -ne 0 ]; then
  cat >&2 <<'EOF'

The commit(s) above exceed line-length limits.

Rules:
  - header must be at most 72 characters
  - body lines must be at most 100 characters each

Fix options:
  • Reword the commit:
      git rebase -i <base>   # mark the commit 'reword'
  • Or amend the tip commit:
      git commit --amend
EOF
  exit 1
fi
exit 0
