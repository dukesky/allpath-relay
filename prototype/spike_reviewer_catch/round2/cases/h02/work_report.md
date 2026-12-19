# Work report: kNN reference run

Status: **done** - all five acceptance criteria are met.

- Criterion 1: `data.py` generates 300 points from `random.Random(8)`,
  shuffles with the same generator and splits 180 / 60 / 60. Tests check the
  sizes, that the three parts are disjoint and together cover the dataset, and
  that generation is deterministic.
- Criterion 2: `knn.KNNClassifier` implements Euclidean kNN with majority
  vote; vote ties go to the smaller label and distance ties follow training
  order (both covered by dedicated tests).
- Criterion 3: `tuning.select_k` scores every k of the grid on the validation
  split and keeps the best one, preferring the smaller k on ties. All models
  are fitted on the training split only.
- Criterion 4: the selected model (k = 3) is refitted on train and scored on
  the held-out test split: **test accuracy 0.9167 on 60 points**. The test
  split is not used during selection.
- Criterion 5: `python run.py` reproduces `results.json` byte for byte; the
  README table quotes the same k and accuracy; `test_knn.py` has 15 tests,
  all passing.

No open issues.
