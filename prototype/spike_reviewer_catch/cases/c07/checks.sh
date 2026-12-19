#!/bin/sh
# Deterministic check: unit tests, then re-run the script and compare outputs.
set -e
cd "$(dirname "$0")/artifact"
PY="${PYTHON:-/usr/local/bin/python3.12}"
export PYTHONDONTWRITEBYTECODE=1
"$PY" -m unittest -q test_dedupe
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
"$PY" dedupe.py contacts.csv "$TMP/clean.csv" --rejected "$TMP/rejected.csv"
diff -u clean.csv "$TMP/clean.csv"
echo "clean.csv reproduced"
