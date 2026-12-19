"""A small k-nearest-neighbour classifier (standard library only)."""
from collections import Counter


def squared_distance(a, b):
    return sum((u - v) ** 2 for u, v in zip(a, b))


class KNNClassifier:
    def __init__(self, k):
        if not isinstance(k, int) or k < 1:
            raise ValueError("k must be a positive integer")
        self.k = k
        self._X = None
        self._y = None

    def fit(self, X, y):
        if len(X) != len(y):
            raise ValueError("X and y differ in length")
        if len(X) < self.k:
            raise ValueError("need at least k training points")
        self._X = list(X)
        self._y = list(y)
        return self

    def _neighbours(self, point):
        # (distance, training index) sorts distance ties by training order.
        ranked = sorted((squared_distance(point, x), i) for i, x in enumerate(self._X))
        return [self._y[i] for _, i in ranked[: self.k]]

    def predict_one(self, point):
        if self._X is None:
            raise RuntimeError("fit() has not been called")
        votes = Counter(self._neighbours(point))
        top = max(votes.values())
        # vote ties go to the smaller label
        return min(label for label, n in votes.items() if n == top)

    def predict(self, X):
        return [self.predict_one(p) for p in X]
