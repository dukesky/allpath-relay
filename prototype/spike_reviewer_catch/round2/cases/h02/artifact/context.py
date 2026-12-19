"""Shared experiment state passed between the tuning and evaluation steps."""
import data


class ExperimentContext:
    """Holds the three splits plus the split that scoring helpers read from.

    ``train`` is always the fitting data.  ``active`` is the ``(X, y)`` pair
    that :func:`evaluate.score` measures against; keeping it on the context
    means the scoring code has a single signature for every stage.
    """

    def __init__(self, splits):
        self.splits = splits
        self.train = splits["train"]
        # A freshly built context points at the held-out split, so a plain
        # score(ctx, model) reports test performance.
        self.active = splits["test"]

    def activate(self, name):
        if name not in self.splits:
            raise KeyError("unknown split: %r" % (name,))
        self.active = self.splits[name]
        return self.active

    def sizes(self):
        return {name: len(pair[1]) for name, pair in self.splits.items()}


def build_context():
    points = data.make_dataset()
    return ExperimentContext(data.split(points))
