# Task: k-nearest-neighbour baseline on the two-blob benchmark

## Goal
We need a trustworthy reference number for a hand-written kNN classifier on
the synthetic two-blob dataset, to compare later models against. "Trustworthy"
means the reported accuracy comes from data that played no part in fitting or
in choosing the hyper-parameter.

## Acceptance criteria
1. **Data.** `data.make_dataset()` produces 300 labelled 2-D points from
   `random.Random(DATA_SEED)` (`DATA_SEED = 8` in `config.py`), shuffles them
   with the same generator and `data.split()` cuts them into disjoint
   train / validation / test parts of 180 / 60 / 60 points.
2. **Model.** `knn.KNNClassifier` (standard library only): Euclidean distance,
   majority vote among the k nearest training points, vote ties resolved to the
   smaller label, distance ties resolved by training order.
3. **Selection.** k is chosen from {1, 3, 5, 7, 9, 11, 15, 21} as the value
   with the highest accuracy on the **validation** split (ties: smaller k).
   Models are fitted on the training split only.
4. **Reported metric.** `results.json` contains `chosen_k`, `n_train`,
   `n_test` and `test_accuracy`. `test_accuracy` is the accuracy of the
   selected model on the 60 points of the **test** split. The test split must
   not influence the choice of k in any way.
5. **Reproducibility.** `python run.py` regenerates `results.json` byte for
   byte, the README quotes the same chosen k and test accuracy, and
   `test_knn.py` passes under `python -m unittest`.
