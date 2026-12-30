#!/usr/bin/env bash
#
# Validates commit-message line lengths:
#   - header (first line) must not exceed 72 characters
#   - body lines must not exceed 100 characters
#
# pre-commit passes the path to the commit-message file as the first
# argument when a hook runs at the `commit-msg` stage.
set -euo pipefail

HEADER_MAX=72
BODY_LINE_MAX=100

msg_file="$1"

# Drop git's scissors line and everything below it (the diff `git commit -v`
# appends), then strip comment lines.
# sed and grep run in the C locale: in a UTF-8 one, a byte that is not valid UTF-8
# makes them drop content, and `|| true` would hide that.
msg="$(LC_ALL=C sed '/^# ------------------------ >8 ------------------------$/,$d' "$msg_file" |
  LC_ALL=C grep -v '^#' || true)"

# Header is the first non-empty line.
header="$(printf '%s\n' "$msg" | LC_ALL=C sed '/^[[:space:]]*$/d' | head -n1 || true)"

fail=0

header_len=${#header}
if [ "$header_len" -gt "$HEADER_MAX" ]; then
  printf '✖   header must not be longer than %d characters, current length is %d [header-max-length]\n' \
    "$HEADER_MAX" "$header_len" >&2
  fail=1
fi

# Body: everything after the first blank separator line.
in_body=0
line_num=0
while IFS= read -r line; do
  if [ "$in_body" -eq 0 ]; then
    if [ -z "$line" ] || [[ "$line" =~ ^[[:space:]]*$ ]]; then
      in_body=1
    fi
    continue
  fi

  line_num=$((line_num + 1))
  line_len=${#line}
  if [ "$line_len" -gt "$BODY_LINE_MAX" ]; then
    printf '✖   body line %d is too long: %d characters, max %d [body-max-line-length]\n' \
      "$line_num" "$line_len" "$BODY_LINE_MAX" >&2
    fail=1
  fi
done <<< "$msg"

if [ "$fail" -ne 0 ]; then
  cat >&2 <<EOF

  Rules:
    - header must be at most $HEADER_MAX characters
    - body lines must be at most $BODY_LINE_MAX characters each
EOF
  exit 1
fi
exit 0
