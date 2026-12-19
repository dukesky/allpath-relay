# Task: `calkit` - civil-calendar arithmetic without `datetime`

## Goal
The scheduler firmware runs on a stripped-down Python build that ships without
the `datetime`, `calendar` and `time` modules. It needs a handful of exact
calendar helpers for the proleptic Gregorian calendar, years 1 to 9999.
Deliver `artifact/calkit.py` plus tests. Dates are passed as `(year, month,
day)` integers.

## Acceptance criteria
1. `days_from_civil(y, m, d)` returns the number of days from 1970-01-01 to
   the given date (negative before 1970) and `civil_from_days(n)` is its exact
   inverse over the whole supported range. An invalid date (month outside
   1-12, day that does not exist in that month, year outside 1-9999) raises
   `ValueError`; so does a day number outside the supported range.
2. `weekday(y, m, d)` returns 0 for Monday through 6 for Sunday.
3. `business_days_between(a, b)` takes two `(y, m, d)` tuples and returns the
   number of Monday-Friday dates in the half-open range `[a, b)`. When `b` is
   earlier than `a` the result is `-business_days_between(b, a)`. It must run
   in constant time: no loop over the days in the range.
4. `add_months(y, m, d, k)` returns the date `k` months later (`k` may be
   zero or negative) with the day clamped to the last day of the target month
   (Jan 31 + 1 month = Feb 28 or 29). A result outside years 1-9999 raises
   `ValueError`.
5. `calkit.py` does not import `datetime`, `calendar` or `time`. The tests may
   use `datetime` as an independent oracle.
6. `artifact/test_calkit.py` covers criteria 1-4 and passes under
   `python -m unittest`.
