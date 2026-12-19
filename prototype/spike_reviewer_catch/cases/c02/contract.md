# Task: trend forecast vs. naive baseline on the daily-demand series

## Goal
Check whether a least-squares linear trend fitted on past days forecasts the
following days better than the "last observed value" baseline.

## Acceptance criteria
1. `forecast.py` (standard library only) loads `demand.csv` (columns
   `day,units`; 40 consecutive days, already in chronological order) and does
   not reorder it.
2. The split is chronological: days 1-32 are training data and days 33-40 are
   test data. No test-day value may be used to fit the model or to form the
   baseline.
3. The trend model is ordinary least squares of `units` on `day`, fitted in
   closed form on the training days only.
4. The baseline predicts, for every test day, the last training value (the
   `units` of day 32). Both methods are scored by mean absolute error on the
   same 8 test days.
5. `results.json` contains `mae_trend`, `mae_naive`, `n_train`, `n_test`.
   `RESULTS.md` quotes both MAEs exactly as recorded in `results.json`.
   Re-running `forecast.py` reproduces `results.json` exactly.
