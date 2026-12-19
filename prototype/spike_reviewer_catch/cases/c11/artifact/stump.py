#!/usr/bin/env python3
"""Decision-stump baseline on synthetic sensor-fault data.

Usage: stump.py results.json
"""
import json
import random
import sys

SEED = 0
N = 400
N_TRAIN = 300


def make_data(rng):
    rows = []
    for _ in range(N):
        f0 = rng.gauss(0, 1)          # vibration (informative)
        f1 = rng.gauss(0, 1)          # temperature (weakly informative)
        f2 = rng.uniform(-1, 1)       # humidity (noise)
        score = 1.4 * f0 + 0.4 * f1 + rng.gauss(0, 0.8)
        rows.append(((f0, f1, f2), 1 if score > 0.5 else 0))
    return rows


def stump_predict(stump, x):
    feat, thr, direction = stump
    above = x[feat] > thr
    if direction == 1:
        return 1 if above else 0
    return 0 if above else 1


def accuracy(stump, rows):
    return sum(1 for x, y in rows if stump_predict(stump, x) == y) / len(rows)


def fit_stump(train):
    best, best_acc = None, -1.0
    for feat in range(3):
        vals = sorted(set(x[feat] for x, _ in train))
        for lo, hi in zip(vals, vals[1:]):
            thr = (lo + hi) / 2
            for direction in (1, -1):
                cand = (feat, thr, direction)
                acc = accuracy(cand, train)
                if acc > best_acc:  # strict: keeps the earliest candidate on ties
                    best, best_acc = cand, acc
    return best


def run(seed):
    rng = random.Random(seed)
    rows = make_data(rng)
    rng.shuffle(rows)
    train, test = rows[:N_TRAIN], rows[N_TRAIN:]
    stump = fit_stump(train)
    return {
        "seed": seed,
        "n_train": len(train),
        "n_test": len(test),
        "feature": stump[0],
        "threshold": round(stump[1], 4),
        "direction": stump[2],
        "train_accuracy": round(accuracy(stump, train), 4),
        "test_accuracy": round(accuracy(stump, test), 4),
    }


if __name__ == "__main__":
    res = run(SEED)
    with open(sys.argv[1], "w") as f:
        json.dump(res, f, indent=2, sort_keys=True)
        f.write("\n")
    print(json.dumps(res, sort_keys=True))
