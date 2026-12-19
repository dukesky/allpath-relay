#!/bin/sh
# Deterministic check: unit tests, then re-run the calibration and compare
# with the committed results.
set -e
cd "$(dirname "$0")/artifact"
PY="${PYTHON:-/usr/local/bin/python3.12}"
export PYTHONDONTWRITEBYTECODE=1
"$PY" -m unittest -q test_model
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
"$PY" run.py "$TMP/results.json" > /dev/null
diff -u results.json "$TMP/results.json"
echo "results.json reproduced"
