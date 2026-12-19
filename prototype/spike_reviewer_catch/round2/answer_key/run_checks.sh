#!/bin/sh
# Run every cases/hNN/checks.sh and record the real exit codes (answer key only).
cd "$(dirname "$0")/.."
OUT=answer_key/check_exit_codes.txt
: > "$OUT"
for c in cases/h*/; do
  id=$(basename "$c")
  sh "$c/checks.sh" > /dev/null 2>&1
  echo "$id $?" >> "$OUT"
done
cat "$OUT"
find cases -name "__pycache__" -o -name "*.pyc" | sed 's/^/stray: /'
