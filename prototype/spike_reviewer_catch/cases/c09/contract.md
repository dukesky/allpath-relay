# Task: logistic-regression reference run on the synthetic click data

## Goal
Establish a reproducible reference accuracy for a hand-written
logistic-regression classifier, so that later model changes have a number to
beat.

## Acceptance criteria
1. `train_eval.py` (standard library only) generates the 300-example synthetic
   dataset with `random.Random(7)` and uses the first 210 examples for
   training and the remaining 90 for testing.
2. The model is logistic regression (two features plus bias) trained by
   full-batch gradient descent for 200 epochs with learning rate 0.1, on the
   training examples only.
3. The script writes `results.json` with `train_accuracy`, `test_accuracy`,
   `n_train` and `n_test`; re-running it reproduces the file exactly.
4. `RESULTS.md` reports train and test accuracy. Every number in it must
   equal the corresponding `results.json` value (accuracies rounded to
   3 decimals).
