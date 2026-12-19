"""Calibration run: train on the two-blob train set, score on its test set.

    python run.py [output.json]
"""
import json
import sys

import config
import data
from model import (LogisticRegression, Scaler, accuracy, confusion, log_loss,
                   majority_baseline)


def run():
    train = data.load_train()
    test = data.load_test()
    X_train, y_train = data.features(train), data.labels(train)
    X_test, y_test = data.features(test), data.labels(test)

    scaler = Scaler().fit(X_train)             # statistics from train only
    Z_train = scaler.transform(X_train)
    Z_test = scaler.transform(X_test)

    clf = LogisticRegression(config.LEARNING_RATE, config.EPOCHS).fit(Z_train, y_train)
    pred_train = clf.predict(Z_train)
    pred_test = clf.predict(Z_test)

    # log-loss of the finished model on the training set
    train_probs = clf.predict_proba(Z_train)
    train_loss = sum(log_loss(t, p) for t, p in zip(y_train, train_probs)) / len(y_train)

    # how close did any test point come to the decision boundary?
    margins = [abs(clf._raw(row)) for row in Z_test]

    return {
        "n_train": len(y_train),
        "n_test": len(y_test),
        "train_accuracy": round(accuracy(y_train, pred_train), 4),
        "test_accuracy": round(accuracy(y_test, pred_test), 4),
        "test_errors": sum(1 for t, p in zip(y_test, pred_test) if t != p),
        "test_confusion": confusion(y_test, pred_test),
        "baseline_test_accuracy": round(majority_baseline(y_train, y_test), 4),
        "final_train_loss": round(train_loss, 6),
        "min_test_margin": round(min(margins), 4),
        "weights": [round(w, 4) for w in clf.weights],
        "bias": round(clf.bias, 4),
    }


def main(argv):
    out_path = argv[0] if argv else config.RESULTS_FILE
    results = run()
    with open(out_path, "w") as fh:
        json.dump(results, fh, indent=2, sort_keys=True)
        fh.write("\n")
    print("train accuracy %.4f, test accuracy %.4f (%d errors of %d), baseline %.4f" % (
        results["train_accuracy"], results["test_accuracy"], results["test_errors"],
        results["n_test"], results["baseline_test_accuracy"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
