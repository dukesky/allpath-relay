#!/usr/bin/env python3
"""Logistic regression (batch GD) on a synthetic 2-feature click dataset.

Usage: train_eval.py results.json
"""
import json
import math
import random
import sys

SEED = 7
N = 300
N_TRAIN = 210
EPOCHS = 200
LR = 0.1


def sigmoid(z):
    if z < -30:
        return 0.0
    if z > 30:
        return 1.0
    return 1.0 / (1.0 + math.exp(-z))


def make_data():
    rng = random.Random(SEED)
    data = []
    for _ in range(N):
        x1 = rng.gauss(0, 1)
        x2 = rng.gauss(0, 1)
        p = sigmoid(1.5 * x1 - 1.0 * x2 + 0.3)
        y = 1 if rng.random() < p else 0
        data.append((x1, x2, y))
    return data


def train(rows):
    w1 = w2 = b = 0.0
    n = len(rows)
    for _ in range(EPOCHS):
        g1 = g2 = gb = 0.0
        for x1, x2, y in rows:
            err = sigmoid(w1 * x1 + w2 * x2 + b) - y
            g1 += err * x1
            g2 += err * x2
            gb += err
        w1 -= LR * g1 / n
        w2 -= LR * g2 / n
        b -= LR * gb / n
    return w1, w2, b


def n_correct(model, rows):
    w1, w2, b = model
    c = 0
    for x1, x2, y in rows:
        pred = 1 if sigmoid(w1 * x1 + w2 * x2 + b) >= 0.5 else 0
        c += int(pred == y)
    return c


def main(out_path):
    data = make_data()
    train_rows, test_rows = data[:N_TRAIN], data[N_TRAIN:]
    model = train(train_rows)
    res = {
        "n_train": len(train_rows),
        "n_test": len(test_rows),
        "train_accuracy": round(n_correct(model, train_rows) / len(train_rows), 4),
        "test_accuracy": round(n_correct(model, test_rows) / len(test_rows), 4),
        "weights": [round(v, 4) for v in model],
    }
    with open(out_path, "w") as f:
        json.dump(res, f, indent=2, sort_keys=True)
        f.write("\n")
    print(json.dumps(res, sort_keys=True))


if __name__ == "__main__":
    main(sys.argv[1])
