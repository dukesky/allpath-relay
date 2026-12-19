#!/bin/sh
# Deterministic check: unit tests, then re-run the script and compare outputs.
set -e
cd "$(dirname "$0")/artifact"
PY="${PYTHON:-/usr/local/bin/python3.12}"
export PYTHONDONTWRITEBYTECODE=1
"$PY" -m unittest -q test_aggregate
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
"$PY" aggregate.py orders.csv "$TMP/summary.csv"
diff -u summary.csv "$TMP/summary.csv"
echo "summary.csv reproduced"
