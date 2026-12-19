# Work report: trend forecast vs. naive baseline

Status: **done**.

- `artifact/forecast.py` loads `demand.csv` in file order, fits a closed-form
  least-squares line on days 1-32 and scores it on days 33-40.
- Baseline is the day-32 value repeated for the 8 test days; both methods are
  scored with MAE on the same 8 days.
- Output: `results.json` (`mae_trend` 2.341, `mae_naive` 10.625, `n_train` 32,
  `n_test` 8, plus slope/intercept). `RESULTS.md` quotes the same numbers.
- `test_forecast.py` (4 tests) checks the OLS helper, the MAE helper, the
  split sizes / baseline value, and that changing test-day values does not
  change the fitted line. All pass; re-running reproduces `results.json`.

All five acceptance criteria are met.
