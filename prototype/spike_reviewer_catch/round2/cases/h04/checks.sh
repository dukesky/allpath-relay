#!/bin/sh
# Deterministic check: unit tests (the suite also runs the doctests) and the
# README examples script.
set -e
cd "$(dirname "$0")/artifact"
PY="${PYTHON:-/usr/local/bin/python3.12}"
export PYTHONDONTWRITEBYTECODE=1
"$PY" -m unittest -q test_tsbucket
"$PY" examples.py > /dev/null
