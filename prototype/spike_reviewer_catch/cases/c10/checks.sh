#!/bin/sh
# Deterministic check: re-run the experiment and compare with the committed output.
set -e
cd "$(dirname "$0")/artifact"
PY="${PYTHON:-/usr/local/bin/python3.12}"
export PYTHONDONTWRITEBYTECODE=1
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
"$PY" experiment.py "$TMP/results.json" > /dev/null
diff -u results.json "$TMP/results.json"
echo "results.json reproduced"
