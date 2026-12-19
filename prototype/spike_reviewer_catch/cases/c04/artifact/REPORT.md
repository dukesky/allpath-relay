# Latency summary: request-log sample of 2026-03-02

Source: `requests.log`, summarised with `summarize.py` (nearest-rank
percentiles, all status codes included). 2 malformed lines were skipped.

| endpoint | count | p50 (ms) | p95 (ms) |
|----------|-------|----------|----------|
| /export  | 5     | 1105     | 1500     |
| /login   | 8     | 66       | 240      |
| /search  | 18    | 138      | 388      |

Notes for the weekly service note:
- `/search` is the busiest endpoint in the sample and stays under 400 ms at p95.
- `/export` is slow by design (batch job); its sample is small (n = 5).
- `/login` has one slow outlier (240 ms) that sets its p95.
