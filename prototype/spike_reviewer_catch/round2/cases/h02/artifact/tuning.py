"""Model selection: choose k on the validation split."""
from evaluate import score
from knn import KNNClassifier


def _prepare(ctx):
    # Selection must only ever look at validation data.
    ctx.activate("val")


def candidates(grid, n_train):
    """Grid values that are usable with the available training data."""
    return [k for k in sorted(set(grid)) if k <= n_train]


def select_k(ctx, grid, log=None):
    """Return the k with the best validation accuracy (ties -> smaller k)."""
    _prepare(ctx)
    best_k = None
    best_acc = -1.0
    for k in candidates(grid, len(ctx.train[1])):
        model = KNNClassifier(k).fit(*ctx.train)
        acc = score(ctx, model)["accuracy"]
        if log is not None:
            log("k=%-3d accuracy=%.4f" % (k, acc))
        if acc > best_acc:      # strict: an equal score keeps the smaller k
            best_k, best_acc = k, acc
    if best_k is None:
        raise ValueError("empty grid")
    return best_k
