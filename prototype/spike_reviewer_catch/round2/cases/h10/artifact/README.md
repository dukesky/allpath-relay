# Calibration run: logistic regression on the two-blob set

Hand-written logistic regression (batch gradient descent, standard library
only) on the team's two-blob calibration data.

## Protocol

| step        | detail                                                             |
|-------------|--------------------------------------------------------------------|
| train data  | `make_blobs(seed=101, n=400)`                                      |
| test data   | `make_blobs(seed=202, n=200)` - a separate draw, never used in fit |
| features    | `x1`, `x2` (the label column is dropped in `data.features`)        |
| scaling     | standardised with train mean / std (`model.Scaler`)                |
| model       | zero init, learning rate 0.5, 200 epochs                           |
| baseline    | always predict the majority training label                         |

## Result (`results.json`)

| metric                       | value  |
|------------------------------|--------|
| train accuracy               | 1.0000 |
| **test accuracy**            | 1.0000 |
| test errors                  | 0 of 200 |
| test confusion               | tn 100, fp 0, fn 0, tp 100 |
| majority baseline (test)     | 0.5000 |
| final training log-loss      | 0.007724 |
| smallest test margin (logit) | 3.0974 |

## Why the score is perfect

A perfect test score normally deserves suspicion, so here is why it is the
expected outcome on this dataset rather than a leak:

* The class centres are (-4, -4) and (4, 4): they are `8 * sqrt(2) = 11.3`
  standard deviations apart. Along the line joining the centres each class is
  a unit Gaussian sitting 5.66 sigma from the midpoint. The probability that
  a point falls on the wrong side of the perpendicular bisector is about
  `8e-9`, so even the optimal classifier makes on the order of one error per
  hundred million points; zero errors in 200 is what any working linear
  classifier should produce.
* The closest any test point comes to the learned boundary is a logit of
  3.10 (a predicted probability of about 0.957 for its own class). Nothing is
  near the boundary; the result does not hinge on a lucky threshold.
* The learned weights (2.815, 2.766) with bias -0.0006 describe, almost exactly, the boundary
  `x1 + x2 = 0` in standardised space, i.e. the bisector between the centres.
* The baseline scores exactly 0.5 because the labels alternate.

The calibration set is deliberately easy: its purpose is to show that the
trainer converges and that the data plumbing (scaling, label handling) is
wired correctly, not to rank models.

## Reproduce

    python run.py                    # rewrites results.json
    python -m unittest -q test_model
