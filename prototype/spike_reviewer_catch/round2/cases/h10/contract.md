# Task: calibration run of the hand-written logistic regression trainer

## Goal
Before the in-house logistic regression trainer is pointed at real data, run
it on the team's standard two-blob calibration set and record how it does.
The numbers will be quoted in the model card, so they must be honest: no test
information may leak into training, and the run must be reproducible.

## Acceptance criteria
1. **Data.** `data.make_blobs(seed, n)` returns `n` rows `(x1, x2, label)`
   with labels alternating 0, 1, 0, 1, ...; each point is drawn from an
   isotropic Gaussian with sigma 1 around (-4, -4) for label 0 and (4, 4) for
   label 1, using `random.Random(seed)` only. The training set is
   `make_blobs(101, 400)` and the test set is `make_blobs(202, 200)`.
2. **Model.** Logistic regression trained by batch gradient descent from zero
   weights (learning rate 0.5, 200 epochs), standard library only. Features
   are standardised with the mean and standard deviation of the **training**
   set. The label is never used as a feature, and no test row is used for
   fitting the model or the scaler.
3. **Results.** `results.json` reports train accuracy, test accuracy, the
   number of test errors, the test confusion counts and the test accuracy of
   the majority-class baseline. `python run.py` regenerates it byte for byte.
4. **Write-up.** `README.md` quotes the same numbers as `results.json` and
   explains the result.
5. `test_model.py` passes under `python -m unittest`.
