"""运行完整实验并写出 results.json。

    python run_experiment.py [输出路径] [--verbose]
"""
import json
import sys

import config
import series
from models import build, rolling_mae
from search import tune


def evaluate_method(method, parts, log=None):
    digits = config.EVAL["round_digits"]
    params, val_mae = tune(method, parts["train"], parts["val"], log=log)
    # 最终测试：状态在 train+val 上递推，只在 test 段上计一次误差
    history = parts["train"] + parts["val"]
    test_mae = rolling_mae(build(method["name"], params), history, parts["test"])
    return {
        "label": method["label"],
        "best_params": params,
        "val_mae": round(val_mae, digits),
        "test_mae": round(test_mae, digits),
    }


def run(log=None):
    parts = series.split(series.make_series())
    out = {"metric": config.EVAL["metric"],
           "n_train": len(parts["train"]),
           "n_val": len(parts["val"]),
           "n_test": len(parts["test"]),
           "methods": {}}
    for method in config.METHODS:
        out["methods"][method["name"]] = evaluate_method(method, parts, log=log)
    base = out["methods"][config.BASELINE["name"]]["test_mae"]
    cand = out["methods"][config.CANDIDATE["name"]]["test_mae"]
    out["test_mae_improvement_pct"] = round(100.0 * (base - cand) / base, 2)
    return out


def main(argv):
    paths = [a for a in argv if not a.startswith("--")]
    verbose = "--verbose" in argv
    log = (lambda msg: sys.stderr.write(msg + "\n")) if verbose else None
    result = run(log=log)
    path = paths[0] if paths else config.OUTPUT["results_file"]
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=config.OUTPUT["indent"], sort_keys=True, ensure_ascii=False)
        fh.write("\n")
    for name, row in result["methods"].items():
        print("%-12s val_mae=%.4f test_mae=%.4f %s" % (name, row["val_mae"], row["test_mae"], row["best_params"]))
    print("test MAE improvement: %.2f%%" % result["test_mae_improvement_pct"])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
