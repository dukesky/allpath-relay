#!/bin/sh
# Deterministic check: re-run the script and compare with the committed output.
set -e
cd "$(dirname "$0")/artifact"
PY="${PYTHON:-/usr/local/bin/python3.12}"
export PYTHONDONTWRITEBYTECODE=1
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
"$PY" summarize.py requests.log "$TMP/summary.json"
diff -u summary.json "$TMP/summary.json"
echo "summary.json reproduced"
