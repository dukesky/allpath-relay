"""Synthetic two-class data and the train/validation/test split."""
import random

import config


def make_dataset(seed=config.DATA_SEED, n=config.N_SAMPLES):
    """Return ``n`` labelled points ``((x1, x2), label)``, already shuffled.

    Labels alternate 0/1 during generation so the classes are balanced; the
    list is then shuffled with the same generator.
    """
    rng = random.Random(seed)
    points = []
    for i in range(n):
        label = i % 2
        cx, cy = config.CLASS_CENTRES[label]
        x1 = rng.gauss(cx, config.CLASS_SIGMA)
        x2 = rng.gauss(cy, config.CLASS_SIGMA)
        points.append(((x1, x2), label))
    rng.shuffle(points)
    return points


def _unzip(rows):
    X = [features for features, _ in rows]
    y = [label for _, label in rows]
    return X, y


def split(points, n_train=config.N_TRAIN, n_val=config.N_VAL, n_test=config.N_TEST):
    """Cut the shuffled points into disjoint train / val / test parts.

    Returns a dict ``name -> (X, y)``.
    """
    if n_train + n_val + n_test != len(points):
        raise ValueError("split sizes must add up to the dataset size")
    a = n_train
    b = n_train + n_val
    return {
        "train": _unzip(points[:a]),
        "val": _unzip(points[a:b]),
        "test": _unzip(points[b:]),
    }


def class_balance(y):
    """Fraction of label 1, used by the README sanity table."""
    return sum(y) / len(y) if y else 0.0
