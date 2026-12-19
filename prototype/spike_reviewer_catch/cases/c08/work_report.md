# Work report: heating-energy regression

Status: **done** - all acceptance criteria satisfied.

- `artifact/fit.py` loads `energy.csv` in file order and splits it
  chronologically 80/20 with `chrono_split`: days 1-32 train, days 33-40 test,
  no overlap between the two sets.
- Closed-form OLS `kwh = a + b * temp_c` fitted on the training rows only:
  slope -0.8977, intercept 30.9215.
- Test-set metrics: MAE 0.98, RMSE 1.23 (n_test = 8), written to
  `results.json` and quoted in `RESULTS.md`.
- `test_fit.py` (3 tests) covers the OLS helper and the split helper; all
  pass. Re-running `fit.py` reproduces `results.json` byte for byte.

Nothing outstanding.
