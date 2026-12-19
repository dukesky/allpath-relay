#!/bin/sh
# Deterministic check: unit tests, then re-run the experiment and compare
# with the committed results.
set -e
cd "$(dirname "$0")/artifact"
PY="${PYTHON:-/usr/local/bin/python3.12}"
export PYTHONDONTWRITEBYTECODE=1
"$PY" -m unittest -q test_forecast
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
"$PY" run_experiment.py "$TMP/results.json" > /dev/null
diff -u results.json "$TMP/results.json"
echo "results.json reproduced"
