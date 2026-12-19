#!/usr/bin/env python3
"""3-NN vs majority-class baseline on synthetic two-blob data, 5 seeds.

Usage: experiment.py results.json
"""
import json
import random
import sys

SEEDS = [0, 1, 2, 3, 4]
N = 200
K = 3


def make_data(rng):
    pts = []
    for _ in range(N):
        y = 1 if rng.random() < 0.4 else 0
        cx, cy = (2.0, 2.0) if y == 1 else (0.0, 0.0)
        pts.append((rng.gauss(cx, 1.2), rng.gauss(cy, 1.2), y))
    return pts


def _dist2(p, q):
    return (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2


def knn_predict(train, p, k=K):
    nearest = sorted(range(len(train)), key=lambda i: (_dist2(train[i], p), i))[:k]
    votes = 0
    for i in nearest:
        votes += train[i][2]
    return 1 if votes * 2 > k else 0


def majority_label(train):
    ones = sum(t[2] for t in train)
    return 1 if ones * 2 > len(train) else 0


def accuracy(preds, rows):
    return sum(1 for p, r in zip(preds, rows) if p == r[2]) / len(rows)


def run_seed(seed):
    rng = random.Random(seed)
    data = make_data(rng)
    idx = list(range(N))
    rng.shuffle(idx)
    train_idx, test_idx = idx[:160], idx[160:]
    assert not set(train_idx) & set(test_idx)
    train = [data[i] for i in train_idx]
    test = [data[i] for i in test_idx]
    knn_acc = accuracy([knn_predict(train, p) for p in test], test)
    maj = majority_label(train)
    base_acc = accuracy([maj] * len(test), test)
    return knn_acc, base_acc


def main(out_path):
    knn, base = [], []
    for s in SEEDS:
        a, b = run_seed(s)
        knn.append(round(a, 6))
        base.append(round(b, 6))
    res = {
        "seeds": SEEDS,
        "knn_acc": knn,
        "baseline_acc": base,
        "knn_mean": round(sum(knn) / len(knn), 6),
        "baseline_mean": round(sum(base) / len(base), 6),
    }
    with open(out_path, "w") as f:
        json.dump(res, f, indent=2)
        f.write("\n")
    print(res)


if __name__ == "__main__":
    main(sys.argv[1])
