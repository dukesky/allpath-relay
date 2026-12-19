#!/bin/sh
# Deterministic check: unit tests, then re-run the simulation with default
# arguments and compare with the committed result.
set -e
cd "$(dirname "$0")/artifact"
PY="${PYTHON:-/usr/local/bin/python3.12}"
export PYTHONDONTWRITEBYTECODE=1
"$PY" -m unittest -q test_bandit
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
"$PY" simulate.py --out "$TMP/run.json" > /dev/null
diff -u results/run.json "$TMP/run.json"
echo "results/run.json reproduced"
