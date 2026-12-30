#!/usr/bin/env bash
# pre-push — flag the EXACT commit(s) whose message would be rejected by the
# GitLab commit-message push rule, before the push leaves your machine.
#
# For each ref being pushed it walks the new commits (those not already on the
# remote) and checks the FULL message the way the server does: ^...$ with no
# multiline flag. That means a valid subject followed by a body FAILS — exactly
# the case that produced "Commit message does not follow the pattern". Reports
# every offender with its short hash and subject, then aborts the push.

set -euo pipefail

pattern='^(Merge.*|Revert.*|((feat|fix|build|docs|style|refactor|perf|test|chore|ci|revert)(\([a-z0-9._-]+\))?(!)?: [a-z0-9].{0,69}))$'

zero='0000000000000000000000000000000000000000'
fail=0

while read -r local_ref local_sha remote_ref remote_sha; do
  [ "$local_sha" = "$zero" ] && continue  # branch deletion

  if [ "$remote_sha" = "$zero" ]; then
    # New branch on the remote: check all commits not reachable from any other ref.
    range="$local_sha --not --remotes"
  else
    range="$remote_sha..$local_sha"
  fi

  for c in $(git rev-list $range); do
    subj="$(git log -1 --pretty=format:'%s' "$c")"
    body="$(git log -1 --pretty=format:'%b' "$c")"

    # GitLab applies ^pattern$ without the multiline flag over the FULL
    # message, so any body (text after the subject) causes a mismatch.
    # Check the subject against the pattern AND reject if a body exists.
    if [ -n "$body" ] || ! printf '%s' "$subj" | grep -Eq "$pattern"; then
      printf '✗ %s  %s\n' "$(git rev-parse --short "$c")" "$subj" >&2
      fail=1
    fi
  done
done

if [ "$fail" -ne 0 ]; then
  cat >&2 <<'EOF'

The commit(s) above fail the GitLab commit-message pattern.
Most common cause: a valid subject but a multi-line BODY — the server matches
^...$ over the whole message with no multiline flag, so any body fails.

Fix options:
  • Reword to a single-line subject:
      git rebase -i <base>   # mark the commit 'reword'
  • Or amend the tip commit:
      git commit --amend      # delete the body, keep a one-line subject
EOF
  exit 1
fi
exit 0
