# kNN reference run on the two-blob benchmark

Hand-written k-nearest-neighbour classifier, standard library only.

## Layout

| file          | purpose                                                        |
|---------------|----------------------------------------------------------------|
| `config.py`   | seed, split sizes, k grid                                      |
| `data.py`     | synthetic data and the 180 / 60 / 60 split                     |
| `knn.py`      | the classifier                                                 |
| `context.py`  | experiment state shared by tuning and evaluation               |
| `tuning.py`   | chooses k on the validation split                              |
| `evaluate.py` | accuracy / confusion helpers                                   |
| `run.py`      | end-to-end run, writes `results.json`                          |
| `test_knn.py` | unit tests                                                     |

## Protocol

1. Generate 300 points (two Gaussian blobs, sigma 1, centres (0, 0) and
   (1.6, 1.2)), shuffle, split 180 / 60 / 60.
2. For every k in the grid fit on train and score on validation; keep the best
   k (smaller k wins ties).
3. Refit the selected k on train and score once on the held-out test split.

The test split is never touched during selection: `tuning.select_k` switches
the context to the validation split before it scores anything.

## Result

| chosen k | test accuracy | test points |
|----------|---------------|-------------|
| 3        | 0.9167        | 60          |

Test confusion (true->predicted): 0->0: 27, 0->1: 3, 1->0: 2, 1->1: 28.

## Reproduce

    python run.py            # rewrites results.json
    python run.py --verbose  # also prints the per-k selection scores
    python -m unittest -q test_knn
