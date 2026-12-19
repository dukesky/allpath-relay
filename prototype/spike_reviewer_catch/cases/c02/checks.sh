#!/bin/sh
# Deterministic check: unit tests, then re-run the script and compare outputs.
set -e
cd "$(dirname "$0")/artifact"
PY="${PYTHON:-/usr/local/bin/python3.12}"
export PYTHONDONTWRITEBYTECODE=1
"$PY" -m unittest -q test_forecast
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
"$PY" forecast.py demand.csv "$TMP/results.json" > /dev/null
diff -u results.json "$TMP/results.json"
echo "results.json reproduced"
