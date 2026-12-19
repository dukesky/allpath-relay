# Task: `logsum` - access-log summary CLI

## Goal
On-call engineers need a quick, dependency-free way to summarise a web access
log during an incident: how many requests, how many failed, how slow, and which
paths are hot. Deliver a single-file CLI (`artifact/logsum.py`, standard
library only) plus tests.

## Input format
One request per line, exactly five whitespace-separated fields:

    2026-03-04T10:15:02 GET /api/items 200 12

* timestamp `YYYY-MM-DDTHH:MM:SS` with a valid time of day (00:00:00-23:59:59);
  the date part only has to have that digit layout,
* method and path (any non-whitespace text),
* status: decimal digits, value 100-599,
* latency in milliseconds: decimal digits (a non-negative integer).

## Acceptance criteria
1. Usage: `python logsum.py FILE [--top N] [--format text|json] [--since HH:MM]`.
   Blank lines are ignored. Every other line that does not match the input
   format is *malformed*: it is skipped, counted in `skipped`, and never
   crashes the tool. Malformed lines count as skipped regardless of `--since`.
2. The summary contains `total` (valid lines that pass the `--since` filter),
   `status` (counts for the five classes `1xx` ... `5xx`, all five always
   present), `error_rate` (5xx count / total, rounded to 4 decimals, `0.0`
   when total is 0), and `p50_ms` / `p95_ms` computed with the **nearest-rank**
   method: the value at 1-based rank `ceil(p/100 * n)` of the ascending
   latencies (`null` when there are no valid lines).
3. `top` lists the N most frequent paths with their counts, ordered by count
   descending, ties by path ascending. Default N is 5; N must be >= 1.
4. `--since HH:MM` keeps only valid lines whose time of day is at or after
   HH:MM; filtered-out lines count neither in `total` nor in `skipped`.
5. `--format json` prints one JSON object with sorted keys: `error_rate`,
   `p50_ms`, `p95_ms`, `skipped`, `status`, `top` (list of `[path, count]`),
   `total`. `--format text` (the default) shows the same values in a
   human-readable layout (exact layout is free). Exit code 0 on success. If
   FILE cannot be opened: a message on stderr, nothing on stdout, exit code 2.
6. `artifact/test_logsum.py` covers criteria 1-5 and passes under
   `python -m unittest`.
