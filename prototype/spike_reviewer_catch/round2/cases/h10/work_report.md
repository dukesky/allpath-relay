# Work report: logistic regression calibration run

Status: **done** - all five acceptance criteria are met.

- Criterion 1: `data.make_blobs(seed, n)` draws alternating-label points from
  unit Gaussians around (-4, -4) and (4, 4) with `random.Random(seed)`;
  train is `make_blobs(101, 400)`, test is `make_blobs(202, 200)`. A test
  confirms the two sets share no points.
- Criterion 2: `model.LogisticRegression` is batch gradient descent from zero
  weights (learning rate 0.5, 200 epochs), standard library only. The scaler
  is fitted on the training features and then applied to both sets; the label
  column is removed by `data.features` before anything reaches the model.
- Criterion 3: `results.json` holds train accuracy, test accuracy, test error
  count, confusion counts and the majority baseline; `python run.py`
  reproduces it byte for byte.
- Criterion 4: the README table matches `results.json` and has a section
  explaining the outcome.
- Criterion 5: `test_model.py` has 16 tests, all passing.

## Result

| metric                   | value          |
|--------------------------|----------------|
| train accuracy           | 1.0000         |
| test accuracy            | **1.0000**     |
| test errors              | 0 of 200       |
| majority baseline (test) | 0.5000         |

The classifier gets every test point right. Final training log-loss is
0.007724 and the test point closest to the decision boundary still has a
logit of 3.10.

No open issues.
