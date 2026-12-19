"""Scoring helpers.  They measure a fitted model on ``ctx.active``."""


def accuracy(y_true, y_pred):
    if len(y_true) != len(y_pred):
        raise ValueError("length mismatch")
    if not y_true:
        raise ValueError("no samples")
    hits = sum(1 for t, p in zip(y_true, y_pred) if t == p)
    return hits / len(y_true)


def confusion(y_true, y_pred):
    """Counts keyed by (true, predicted)."""
    table = {(0, 0): 0, (0, 1): 0, (1, 0): 0, (1, 1): 0}
    for t, p in zip(y_true, y_pred):
        table[(t, p)] += 1
    return table


def score(ctx, model):
    """Accuracy, sample count and confusion table of ``model`` on the active split."""
    X, y = ctx.active
    pred = model.predict(X)
    table = confusion(y, pred)
    return {
        "accuracy": accuracy(y, pred),
        "n": len(y),
        "confusion": {"%d->%d" % key: n for key, n in sorted(table.items())},
    }
