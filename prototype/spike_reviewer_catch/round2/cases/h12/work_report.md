# Work report: temperature ingest

Status: **done** - all six acceptance criteria are met.

- Criterion 1: `python ingest.py INPUT.csv OUT_DIR` creates `OUT_DIR` if
  needed and exits 0; an unreadable input or a missing column gives a message
  on stderr and exit code 2 without creating the output directory.
- Criterion 2: Fahrenheit values are converted with exact `Decimal`
  arithmetic and rounded half up to two decimals; `clean.csv` has the header
  `sensor_id,ts,celsius` and is sorted by `(sensor_id, ts)`.
- Criterion 3: readings with an unknown unit, an unparseable value or a
  Celsius value outside [-60, 60] are diverted to the quarantine together
  with their reason (checked in the required order: unit, value, range) and
  never reach `clean.csv`. Covered by `test_reject_reasons_and_order`,
  `test_range_limits_are_inclusive` and
  `test_invalid_readings_are_quarantined`.
- Criterion 4: validation runs before de-duplication, so an invalid reading
  never claims a `(sensor_id, ts)` slot; the first valid reading wins and
  later ones are counted as duplicates.
- Criterion 5: `summary.json` reports `read`, `clean`, `rejected` and
  `duplicates` (plus a per-reason breakdown and the list of affected
  sensors); `read == clean + rejected + duplicates` is asserted in the tests.
- Criterion 6: `test_ingest.py` has 14 tests (6 for conversion and
  validation, 8 end-to-end through `main()`); all pass.

Sample run on `sample/readings.csv`: 16 read, 8 clean, 6 rejected
(1 unknown unit, 2 unparseable, 3 out of range), 2 duplicates.

The quarantine handling was walked through in design review DP-482 and is
signed off (see "Review status" in the README). No open issues.
