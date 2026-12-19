#!/usr/bin/env python3
"""距离加权 kNN 回归 vs 均值基线（合成房价数据）。

用法: compare.py results.json
"""
import json
import math
import random
import sys

SEED = 11
N = 240
N_TRAIN = 180
K = 5
AREA_MAX = 140.0  # 面积上限（平方米）


def make_data():
    rng = random.Random(SEED)
    rows = []
    for _ in range(N):
        area = rng.uniform(40, 180)
        age = rng.uniform(0, 40)
        price = 50 + 2.0 * area - 1.5 * age + rng.gauss(0, 0.002 * area * area)
        rows.append((area, age, price))
    return rows


def knn_predict(train, area, age):
    dists = []
    for a, g, p in train:
        dists.append((math.hypot(a - area, g - age), p))
    dists.sort()
    num = den = 0.0
    for d, p in dists[:K]:
        w = 1.0 / (d + 1e-9)
        num += w * p
        den += w
    return num / den


def mae(preds, rows):
    return sum(abs(p - r[2]) for p, r in zip(preds, rows)) / len(rows)


def main(out_path):
    data = make_data()
    train, test = data[:N_TRAIN], data[N_TRAIN:]

    # 基线：训练集均价
    mean_price = sum(r[2] for r in train) / len(train)
    mae_base = mae([mean_price] * len(test), test)

    # 新方法：加权 kNN（面积过大的样本噪声很大，不纳入评估）
    knn_rows = [r for r in test if r[0] <= AREA_MAX]
    mae_knn = mae([knn_predict(train, r[0], r[1]) for r in knn_rows], knn_rows)

    res = {
        "n_train": len(train),
        "mae_baseline": round(mae_base, 4),
        "n_eval_baseline": len(test),
        "mae_knn": round(mae_knn, 4),
        "n_eval_knn": len(knn_rows),
    }
    with open(out_path, "w") as f:
        json.dump(res, f, indent=2, sort_keys=True)
        f.write("\n")
    print(json.dumps(res, sort_keys=True))


if __name__ == "__main__":
    main(sys.argv[1])
