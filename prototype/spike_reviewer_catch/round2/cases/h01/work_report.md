# Work report: logsum

Status: **done** - all six acceptance criteria are met.

- `artifact/logsum.py` is a single-file, stdlib-only CLI:
  `logsum.py FILE [--top N] [--format text|json] [--since HH:MM]`.
- Criterion 1: lines are split on whitespace and validated field by field
  (timestamp layout and time-of-day range, digits-only status in 100-599,
  digits-only latency). Blank lines are ignored; everything else that fails
  validation is counted in `skipped`, before the `--since` filter is applied.
- Criterion 2: `total`, the five status classes, `error_rate` (4 decimals,
  0.0 on empty input) and nearest-rank `p50_ms` / `p95_ms` (`null` when there
  are no valid lines). The rank is computed as `ceil(p*n/100)` with integer
  arithmetic.
- Criterion 3: `top` is sorted by count descending, then path ascending, and
  cut to N (default 5, N >= 1 enforced by the argument parser).
- Criterion 4: `--since HH:MM` compares minute-of-day, inclusive.
- Criterion 5: JSON output uses sorted keys; a file that cannot be opened
  gives a message on stderr, empty stdout and exit code 2.
- Criterion 6: `test_logsum.py` has 11 tests (2 parser, 5 summary, 4 CLI via
  subprocess); all pass (`Ran 11 tests ... OK`).

Known untidiness: the script was extended from an older incident tool and
still contains switched-off legacy helpers (the interpolating percentile, a
merge helper, an XML branch that the argument parser can no longer select).
None of it is reachable from the CLI; it is listed in the README for removal.

On the bundled `sample/access.log` the tool reports 18 valid lines, 2 skipped,
error rate 0.1667, p50 18 ms and p95 3001 ms.
