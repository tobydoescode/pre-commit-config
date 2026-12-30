#!/usr/bin/env bash
# pre-push — flag commits whose header or body lines exceed length limits,
# before the push leaves your machine.
#
# For each ref being pushed it walks the new commits (those not already on
# the remote) and checks:
#   - header (subject) must not exceed 72 characters
#   - body lines must not exceed 100 characters
#
# Reports every offender with its short hash and the violation, then
# aborts the push.
set -euo pipefail

HEADER_MAX=72
BODY_LINE_MAX=100

zero='0000000000000000000000000000000000000000'
fail=0

while read -r local_ref local_sha remote_ref remote_sha; do
  [ "$local_sha" = "$zero" ] && continue  # branch deletion

  if [ "$remote_sha" = "$zero" ]; then
    range="$local_sha --not --remotes"
  else
    range="$remote_sha..$local_sha"
  fi

  for c in $(git rev-list $range); do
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
