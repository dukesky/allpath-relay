# Task: heating-energy regression with a chronological hold-out

## Goal
Estimate how well daily heating energy (`kwh`) can be predicted from outdoor
temperature (`temp_c`) on days the model has not seen, using the small
`energy.csv` sample (40 consecutive days, in chronological order).

## Acceptance criteria
1. `fit.py` (standard library only) loads `energy.csv` (columns
   `day,temp_c,kwh`) and keeps the rows in file order.
2. The split is chronological 80/20: the test set is the last 8 rows
   (days 33-40) and the training set is the 32 rows before it (days 1-32).
   No row may appear in both sets, and no test row may influence the fitted
   coefficients.
3. The model is ordinary least squares `kwh = a + b * temp_c`, fitted in
   closed form on the training rows only.
4. `results.json` contains `slope`, `intercept`, `mae`, `rmse` (both on the
   test set) and `n_test`; re-running `fit.py` reproduces it exactly.
5. `RESULTS.md` quotes MAE and RMSE equal to `results.json` rounded to
   2 decimals. `test_fit.py` covers the OLS helper and the split helper and
   passes.
