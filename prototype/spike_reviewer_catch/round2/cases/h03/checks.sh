#!/bin/sh
# Deterministic check: run the unit tests.
set -e
cd "$(dirname "$0")/artifact"
PY="${PYTHON:-/usr/local/bin/python3.12}"
export PYTHONDONTWRITEBYTECODE=1
"$PY" -m unittest -q test_invoice_report
