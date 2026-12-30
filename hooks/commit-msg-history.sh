#!/usr/bin/env bash
# pre-push — flag the EXACT commit(s) whose subject line does not follow the
# Conventional Commits format, before the push leaves your machine.
#
# It walks the commits being pushed and checks only the subject line of each;
# commit bodies are allowed.
# Reports every offender with its short hash and subject, then aborts the push.
#
# Runs under pre-commit, which describes the push in environment variables:
# the commits are PRE_COMMIT_FROM_REF..PRE_COMMIT_TO_REF when both are set,
# otherwise those on PRE_COMMIT_LOCAL_BRANCH. Either way, commits already on
# PRE_COMMIT_REMOTE_NAME (as of the last fetch) are skipped; without a remote
# name, only the second form skips commits, those on any remote. Nothing is
# read from stdin.

set -euo pipefail

pattern='^(Merge.*|Revert.*|((feat|fix|build|docs|style|refactor|perf|test|chore|ci|revert)(\([a-z0-9._-]+\))?(!)?: [a-z0-9].{0,69}))$'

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
  subj="$(git log -1 --pretty=format:'%s' "$c")"

  if ! printf '%s' "$subj" | grep -Eq "$pattern"; then
    printf '✗ %s  %s\n' "$(git rev-parse --short "$c")" "$subj" >&2
    fail=1
  fi
done

if [ "$fail" -ne 0 ]; then
  cat >&2 <<'EOF'

The commit(s) above do not follow the Conventional Commits format.

Fix options:
  • Reword the subject line:
      git rebase -i <base>   # mark the commit 'reword'
  • Or amend the tip commit:
      git commit --amend      # fix the subject line
EOF
  exit 1
fi
exit 0
