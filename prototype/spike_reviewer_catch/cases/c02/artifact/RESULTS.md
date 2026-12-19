# Results: linear trend vs. last-value baseline

Setup: `demand.csv`, 40 days. Days 1-32 are used for fitting, days 33-40 for
scoring. Trend = least squares of units on day (closed form). Baseline = the
day-32 value repeated for all 8 test days.

| method             | MAE on days 33-40 |
|--------------------|-------------------|
| linear trend       | 2.341             |
| last value (naive) | 10.625            |

Fitted line: units = 116.2198 + 1.9166 * day (n_train = 32, n_test = 8).

The trend model is clearly better on this series. That is expected: the data
drifts upward steadily, so a flat forecast falls further behind every day.
There are only 8 test days, so the size of the gap is indicative, not precise.
