# Task: k-NN sanity experiment on the synthetic "two blobs" data

## Goal
Show whether a hand-written 3-nearest-neighbour classifier beats a
majority-class baseline on a small synthetic 2-D dataset, with enough
repetition that the answer is not a single-seed fluke.

## Acceptance criteria
1. `experiment.py` uses only the standard library. For each seed it generates
   200 points with `random.Random(seed)`: label 1 with probability 0.4, and a
   2-D Gaussian blob per class.
2. For each seed the examples are shuffled (same seeded generator) and split
   160 train / 40 test; no example index may be in both parts.
3. The experiment is run for seeds 0, 1, 2, 3 and 4. `results.json` records
   the per-seed test accuracy of k-NN and of the baseline, and the mean of
   each over the five seeds.
4. The majority-class baseline is determined from the same training split and
   scored on the same test split as k-NN, for every seed.
5. `RESULTS.md` reports the two mean accuracies, equal to the `results.json`
   means rounded to 3 decimals. Re-running `experiment.py` reproduces
   `results.json` exactly.
