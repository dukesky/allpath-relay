#!/usr/bin/env python3
"""Linear-trend forecast vs. last-value baseline on demand.csv.

Usage: forecast.py demand.csv results.json
"""
import csv
import json
import sys

N_TRAIN = 32  # days 1-32 train, the rest test


def load(path):
    days, units = [], []
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            days.append(int(row["day"]))
            units.append(float(row["units"]))
    return days, units


def ols_fit(xs, ys):
    """Closed-form least squares for y = a + b*x; returns (a, b)."""
    n = len(xs)
    mx = sum(xs) / n
    my = sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    b = sxy / sxx
    a = my - b * mx
    return a, b


def mae(pred, actual):
    tot = 0.0
    for p, a in zip(pred, actual):
        tot += abs(p - a)
    return tot / len(actual)


def run(days, units):
    tr_x, tr_y = days[:N_TRAIN], units[:N_TRAIN]
    te_x, te_y = days[N_TRAIN:], units[N_TRAIN:]
    a, b = ols_fit(tr_x, tr_y)
    trend_pred = [a + b * x for x in te_x]
    naive_pred = [tr_y[-1] for _ in te_x]
    return {
        "n_train": len(tr_x),
        "n_test": len(te_x),
        "slope": round(b, 4),
        "intercept": round(a, 4),
        "mae_trend": round(mae(trend_pred, te_y), 3),
        "mae_naive": round(mae(naive_pred, te_y), 3),
    }


if __name__ == "__main__":
    d, u = load(sys.argv[1])
    res = run(d, u)
    with open(sys.argv[2], "w") as f:
        json.dump(res, f, indent=2, sort_keys=True)
        f.write("\n")
    print(res)
