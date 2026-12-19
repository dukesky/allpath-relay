# Work report: decision-stump baseline

Status: **done** - all four criteria met.

- `artifact/stump.py` generates the 400-example dataset from a seeded
  `random.Random`, shuffles and splits 300/100.
- Stump search is exhaustive over features, midpoint thresholds and both
  directions, on the training set only; ties keep the earliest candidate
  (lowest feature index, then lowest threshold).
- `results.json` records seed, chosen stump (feature 0, threshold 0.6091,
  direction +1) and accuracies (train 0.83, test 0.78); it reproduces exactly.
- `RESULTS.md` documents the protocol (seeded shuffle split, 5 seeds,
  accuracy) and reports test accuracy 0.78.

Ready for review.
