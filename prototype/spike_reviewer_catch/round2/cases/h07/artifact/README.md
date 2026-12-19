# calkit

Exact civil-calendar arithmetic (proleptic Gregorian, years 1-9999) in pure
integer maths. It exists because the scheduler's interpreter has no
`datetime`, `calendar` or `time`.

```python
>>> import calkit
>>> calkit.days_from_civil(2000, 3, 1)
11017
>>> calkit.civil_from_days(11016)
(2000, 2, 29)
>>> calkit.weekday(2024, 7, 1)          # Monday
0
>>> calkit.business_days_between((2024, 7, 5), (2024, 7, 8))
1
>>> calkit.add_months(2024, 1, 31, 1)
(2024, 2, 29)
```

## How it works

The formulas are closed-form; there are no per-day or per-month loops and no
tables other than twelve small weekday terms.

* **Day numbers.** Years are treated as starting on 1 March, which pushes the
  leap day to the very end of the year. Time is cut into 400-year *eras* of
  146097 days. Within an era, the day of the (March-based) year for month
  index `mp` (March = 0) is `(153*mp + 2)//5`, a linear expression that
  reproduces the 31/30/31/30/31 month pattern exactly. `civil_from_days`
  runs the same steps backwards.
* **Leap years** use `year % 4 == 0 and (year % 25 != 0 or year % 16 == 0)`,
  which is equivalent to the usual 4/100/400 rule.
* **Month lengths** use the parity of `month + (month >> 3)`: months
  alternate 31/30 and the pattern restarts in August.
* **Weekday** is a closed form over the March-shifted year plus a per-month
  term; the result is rotated so that Monday is 0.
* **Business days** split the range into whole weeks (five business days
  each) and a remainder of at most six days. The weekend days in the
  remainder are the overlap of `[first, first + rest)` with `[5, 7)` on a
  weekday number line - an interval intersection instead of a loop.

Although the code looks unusual, every function is checked against
`datetime` in the tests: every single day from 1899 to 2101, a sample across
the whole 1-9999 range, the days around nine century boundaries, and business-day counts
against a day-by-day walk.

## Tests

    python -m unittest -q test_calkit
