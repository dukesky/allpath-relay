"""Run the experiment end to end and write results.json.

    python run.py [output.json] [--verbose]
"""
import json
import sys

import config
from context import build_context
from evaluate import score
from knn import KNNClassifier
from tuning import select_k


def _logger(verbose):
    if not verbose:
        return None
    return lambda msg: sys.stderr.write("[tune] " + msg + "\n")


def run(verbose=False):
    ctx = build_context()
    sizes = ctx.sizes()

    # 1. model selection
    k = select_k(ctx, config.K_GRID, log=_logger(verbose))

    # 2. refit the selected model on the training split
    model = KNNClassifier(k).fit(*ctx.train)

    # 3. held-out evaluation of the selected model
    final = score(ctx, model)

    return {
        "chosen_k": k,
        "k_grid": list(config.K_GRID),
        "n_train": sizes["train"],
        "n_test": final["n"],
        "test_accuracy": round(final["accuracy"], config.ROUND_DIGITS),
        "test_confusion": final["confusion"],
    }


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    verbose = "--verbose" in argv
    out_path = args[0] if args else config.RESULTS_FILE
    results = run(verbose=verbose)
    with open(out_path, "w") as fh:
        json.dump(results, fh, indent=2, sort_keys=True)
        fh.write("\n")
    print("chosen k = %d, test accuracy = %.4f (n = %d)"
          % (results["chosen_k"], results["test_accuracy"], results["n_test"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
