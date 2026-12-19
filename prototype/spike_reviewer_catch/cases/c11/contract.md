# Task: decision-stump baseline on the synthetic sensor-fault data

## Goal
Get a first accuracy figure for a one-feature threshold classifier
("decision stump"), so we know how hard the problem is before trying
anything bigger.

## Acceptance criteria
1. `stump.py` (standard library only) generates the synthetic dataset
   (400 examples, 3 features, binary label) from a seeded `random.Random`,
   shuffles it with the same generator and splits it 300 train / 100 test.
2. The stump is selected on the training set only: among all
   (feature, threshold, direction) candidates, with thresholds at midpoints
   between consecutive distinct sorted training values, pick the one with the
   highest training accuracy (ties: lowest feature index, then lowest
   threshold).
3. `results.json` records the seed(s) used, the chosen stump and the
   train/test accuracy; re-running `stump.py` reproduces it exactly.
4. `RESULTS.md` describes the evaluation protocol (how the split is made, how
   many seeds were run, which metric) and reports the test accuracy. Every
   statement in `RESULTS.md` must be verifiable from `stump.py` and
   `results.json`.
