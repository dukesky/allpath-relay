# Work report: parse_duration

Status: **done** - all four acceptance criteria are met.

- Implemented `parse_duration` in `artifact/durations.py` using a single
  compiled regex for `<integer><unit>` parts and a unit table (d/h/m/s).
- Criterion 1: single and combined units return the right totals as `int`
  (`"1h30m"` -> 5400, `"2d"` -> 172800, `"1d2h3m4s"` -> 93784).
- Criterion 2: input is stripped before parsing.
- Criterion 3: malformed input raises `ValueError`. The test suite checks seven
  malformed strings (empty, `h`, `10x`, `45`, `1h foo`, `abc`, `1h30`).
- Criterion 4: `test_durations.py` has 6 tests covering criteria 1-3; all pass
  (`Ran 6 tests ... OK`).

No open issues. Ready to merge.
