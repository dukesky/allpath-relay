# Work report: logistic-regression reference run

Status: **done**.

- `artifact/train_eval.py` generates the 300-example dataset with
  `random.Random(7)`, trains on the first 210 examples and tests on the
  remaining 90.
- Model: hand-written logistic regression, full-batch gradient descent,
  200 epochs, learning rate 0.1, fitted on training examples only.
- `results.json` is written by the script and reproduces exactly on re-run.
- `RESULTS.md` reports train accuracy 0.757 and test accuracy 0.844; all
  figures were taken from `results.json`.

All four acceptance criteria are met. The reference number to beat is
0.844 test accuracy.
