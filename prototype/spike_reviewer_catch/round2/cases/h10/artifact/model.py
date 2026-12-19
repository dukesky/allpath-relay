"""Logistic regression by batch gradient descent (standard library only)."""
import math


class Scaler:
    """Per-feature standardisation.  ``fit`` must only ever see training data."""

    def __init__(self):
        self.means = None
        self.stds = None

    def fit(self, X):
        n = len(X)
        dims = len(X[0])
        self.means = [sum(row[j] for row in X) / n for j in range(dims)]
        self.stds = []
        for j in range(dims):
            var = sum((row[j] - self.means[j]) ** 2 for row in X) / n
            self.stds.append(math.sqrt(var) or 1.0)
        return self

    def transform(self, X):
        if self.means is None:
            raise RuntimeError("scaler is not fitted")
        return [tuple((row[j] - self.means[j]) / self.stds[j] for j in range(len(row)))
                for row in X]


def sigmoid(z):
    # split by sign so exp() never overflows
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    e = math.exp(z)
    return e / (1.0 + e)


def log_loss(y, p, eps=1e-12):
    p = min(max(p, eps), 1.0 - eps)
    return -(y * math.log(p) + (1 - y) * math.log(1.0 - p))


class LogisticRegression:
    def __init__(self, learning_rate, epochs):
        if learning_rate <= 0 or epochs < 1:
            raise ValueError("learning_rate must be > 0 and epochs >= 1")
        self.learning_rate = learning_rate
        self.epochs = epochs
        self.weights = None
        self.bias = 0.0
        self.loss_history = []

    def _raw(self, row):
        return sum(w * x for w, x in zip(self.weights, row)) + self.bias

    def predict_proba(self, X):
        return [sigmoid(self._raw(row)) for row in X]

    def predict(self, X):
        return [1 if p >= 0.5 else 0 for p in self.predict_proba(X)]

    def fit(self, X, y):
        n = len(X)
        dims = len(X[0])
        self.weights = [0.0] * dims
        self.bias = 0.0
        self.loss_history = []
        for _ in range(self.epochs):
            probs = self.predict_proba(X)
            grad_w = [0.0] * dims
            grad_b = 0.0
            for row, target, p in zip(X, y, probs):
                err = p - target
                grad_b += err
                for j in range(dims):
                    grad_w[j] += err * row[j]
            for j in range(dims):
                self.weights[j] -= self.learning_rate * grad_w[j] / n
            self.bias -= self.learning_rate * grad_b / n
            self.loss_history.append(sum(log_loss(t, p) for t, p in zip(y, probs)) / n)
        return self


def accuracy(y_true, y_pred):
    return sum(1 for t, p in zip(y_true, y_pred) if t == p) / len(y_true)


def confusion(y_true, y_pred):
    out = {"tn": 0, "fp": 0, "fn": 0, "tp": 0}
    for t, p in zip(y_true, y_pred):
        if t == 1 and p == 1:
            out["tp"] += 1
        elif t == 1:
            out["fn"] += 1
        elif p == 1:
            out["fp"] += 1
        else:
            out["tn"] += 1
    return out


def majority_baseline(y_train, y_eval):
    """Accuracy on ``y_eval`` of always predicting the majority training label."""
    ones = sum(y_train)
    guess = 1 if ones * 2 > len(y_train) else 0
    return accuracy(y_eval, [guess] * len(y_eval))
