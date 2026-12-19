#!/usr/bin/env python3
"""OLS of heating energy on temperature with a chronological hold-out.

Usage: fit.py energy.csv results.json
"""
import csv
import json
import math
import sys


def load(path):
    rows = []
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            rows.append((int(r["day"]), float(r["temp_c"]), float(r["kwh"])))
    return rows


def chrono_split(rows, test_frac=0.2):
    """Chronological split: the last `test_frac` of the rows is the test set."""
    cut = int(len(rows) * (1 - test_frac))
    train = [r for i, r in enumerate(rows) if i <= cut]
    test = [r for i, r in enumerate(rows) if i >= cut]
    return train, test


def ols_fit(xs, ys):
    """Closed-form least squares for y = a + b*x; returns (a, b)."""
    n = len(xs)
    mx = sum(xs) / n
    my = sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    b = sxy / sxx
    return my - b * mx, b


def evaluate(rows):
    train, test = chrono_split(rows)
    a, b = ols_fit([r[1] for r in train], [r[2] for r in train])
    errs = [(a + b * r[1]) - r[2] for r in test]
    mae = sum(abs(e) for e in errs) / len(errs)
    rmse = math.sqrt(sum(e * e for e in errs) / len(errs))
    return {
        "slope": round(b, 4),
        "intercept": round(a, 4),
        "mae": round(mae, 4),
        "rmse": round(rmse, 4),
        "n_test": len(test),
    }


def main(argv):
    res = evaluate(load(argv[1]))
    with open(argv[2], "w") as f:
        json.dump(res, f, indent=2, sort_keys=True)
        f.write("\n")
    print(json.dumps(res, sort_keys=True))


if __name__ == "__main__":
    main(sys.argv)
