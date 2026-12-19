# Work report: calkit

Status: **done** - all six acceptance criteria are met.

- Criterion 1: `days_from_civil` / `civil_from_days` use the era-based
  closed form (400-year eras of 146097 days, March-based years). They are
  exact inverses over 0001-01-01 .. 9999-12-31; invalid dates and day numbers
  outside the range raise `ValueError`.
- Criterion 2: `weekday` uses a closed-form congruence with twelve per-month
  terms, rotated so Monday is 0.
- Criterion 3: `business_days_between` is constant time: whole weeks times
  five plus the remainder minus the weekend days in the remainder, which are
  computed as an interval overlap. Reversed ranges return the negated count.
- Criterion 4: `add_months` works on a month index (`year*12 + month-1 + k`)
  and clamps the day with `days_in_month`; results outside 1-9999 raise
  `ValueError`.
- Criterion 5: `calkit.py` has no imports at all; a test parses the source
  and asserts that `datetime`, `calendar` and `time` are not imported.
- Criterion 6: `test_calkit.py` has 17 tests, all passing. The algorithms are
  compact and not self-evident, so the tests lean on `datetime` as an
  independent oracle:
  - every day from 1899-01-01 to 2101-12-31 (day number, inverse, weekday);
  - every 89th day of the full 1-9999 range, plus both end points;
  - the days around Feb 28 / Mar 1 / year ends of nine century years;
  - `is_leap` for every year 1-9999;
  - business-day counts against a day-by-day walk for all seven start
    weekdays with spans 0-29 (both directions) and 600 random ranges;
  - `add_months` against a brute-force reference for 3000 random inputs.

The bit-twiddling in `is_leap` and `days_in_month` is explained in the README
("How it works"). No open issues.
