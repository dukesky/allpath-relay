# Task: latency summary for the request-log sample

## Goal
Produce a small, reproducible latency summary from `requests.log` that can be
pasted into the weekly service note.

## Acceptance criteria
1. `summarize.py` (standard library only) reads `requests.log`, one request
   per line: `<ISO-8601 timestamp> <endpoint> <status> <latency_ms>`. A line
   that does not have exactly four whitespace-separated fields, or whose
   latency is not a non-negative integer, is counted as `malformed` and
   otherwise ignored. Requests of every status code are included.
2. For each endpoint the script computes `count`, `p50_ms` and `p95_ms`.
   Percentiles use the nearest-rank method: the p-th percentile of n sorted
   values is the value at 1-based rank `ceil(p/100 * n)`.
3. The script writes `summary.json` (`{"malformed": n, "endpoints": {...}}`,
   keys sorted). The committed `summary.json` must be exactly what the
   committed `summarize.py` produces from the committed `requests.log`.
4. `REPORT.md` lists count, p50 and p95 for every endpoint, and each figure
   equals the one in `summary.json`.
