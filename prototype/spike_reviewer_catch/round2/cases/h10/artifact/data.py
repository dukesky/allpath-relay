"""The two-blob calibration dataset."""
import random

import config


def make_blobs(seed, n):
    """``n`` rows ``(x1, x2, label)``.

    Labels alternate 0, 1, 0, 1, ... so the classes are balanced.  Each point
    is drawn from an isotropic Gaussian (sigma = config.SIGMA) around the
    centre of its class.  All randomness comes from ``random.Random(seed)``.
    """
    if n <= 0:
        raise ValueError("n must be positive")
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        label = i % 2
        cx, cy = config.CENTRES[label]
        rows.append((rng.gauss(cx, config.SIGMA), rng.gauss(cy, config.SIGMA), label))
    return rows


def load_train():
    return make_blobs(config.TRAIN_SEED, config.N_TRAIN)


def load_test():
    return make_blobs(config.TEST_SEED, config.N_TEST)


def features(rows):
    """Feature vectors only - the label column is dropped here."""
    return [(row[0], row[1]) for row in rows]


def labels(rows):
    return [row[2] for row in rows]
