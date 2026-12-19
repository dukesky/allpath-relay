import math
import unittest

import config
import data
from model import (LogisticRegression, Scaler, accuracy, confusion, log_loss,
                   majority_baseline, sigmoid)
from run import run


class DataTests(unittest.TestCase):
    def test_shapes_and_alternating_labels(self):
        train, test = data.load_train(), data.load_test()
        self.assertEqual((len(train), len(test)), (400, 200))
        self.assertEqual(data.labels(train)[:6], [0, 1, 0, 1, 0, 1])
        self.assertEqual(sum(data.labels(train)), 200)
        self.assertEqual(sum(data.labels(test)), 100)

    def test_deterministic_and_seed_dependent(self):
        self.assertEqual(data.make_blobs(101, 50), data.make_blobs(101, 50))
        self.assertNotEqual(data.make_blobs(101, 50), data.make_blobs(202, 50))

    def test_train_and_test_share_no_points(self):
        train = {(r[0], r[1]) for r in data.load_train()}
        test = {(r[0], r[1]) for r in data.load_test()}
        self.assertEqual(len(train), 400)
        self.assertEqual(len(test), 200)
        self.assertEqual(train & test, set())

    def test_points_cluster_around_their_centres(self):
        rows = data.load_train()
        for label, (cx, cy) in config.CENTRES.items():
            pts = [r for r in rows if r[2] == label]
            mx = sum(r[0] for r in pts) / len(pts)
            my = sum(r[1] for r in pts) / len(pts)
            self.assertAlmostEqual(mx, cx, delta=0.25)
            self.assertAlmostEqual(my, cy, delta=0.25)
            spread = math.sqrt(sum((r[0] - mx) ** 2 for r in pts) / len(pts))
            self.assertAlmostEqual(spread, 1.0, delta=0.2)

    def test_features_drop_the_label(self):
        rows = [(1.0, 2.0, 1), (3.0, 4.0, 0)]
        self.assertEqual(data.features(rows), [(1.0, 2.0), (3.0, 4.0)])
        self.assertEqual(data.labels(rows), [1, 0])

    def test_rejects_empty_request(self):
        with self.assertRaises(ValueError):
            data.make_blobs(1, 0)


class ScalerTests(unittest.TestCase):
    def test_standardises_with_fitted_statistics(self):
        X = [(0.0, 10.0), (2.0, 10.0), (4.0, 10.0)]
        sc = Scaler().fit(X)
        self.assertEqual(sc.means, [2.0, 10.0])
        self.assertAlmostEqual(sc.stds[0], math.sqrt(8 / 3))
        self.assertEqual(sc.stds[1], 1.0)          # constant column -> no division by zero
        Z = sc.transform([(2.0, 11.0)])
        self.assertEqual(Z, [(0.0, 1.0)])

    def test_transform_before_fit(self):
        with self.assertRaises(RuntimeError):
            Scaler().transform([(1.0, 2.0)])


class ModelTests(unittest.TestCase):
    def test_sigmoid(self):
        self.assertEqual(sigmoid(0.0), 0.5)
        self.assertAlmostEqual(sigmoid(2.0) + sigmoid(-2.0), 1.0)
        self.assertEqual(sigmoid(-1000.0), 0.0)
        self.assertEqual(sigmoid(1000.0), 1.0)

    def test_log_loss(self):
        self.assertAlmostEqual(log_loss(1, 0.5), math.log(2))
        self.assertTrue(math.isfinite(log_loss(1, 0.0)))

    def test_one_gradient_step_by_hand(self):
        # zero weights -> p = 0.5 everywhere; grad_w = mean((p - y) * x)
        X = [(1.0,), (-1.0,)]
        y = [1, 0]
        clf = LogisticRegression(1.0, 1).fit(X, y)
        self.assertAlmostEqual(clf.weights[0], 0.5)
        self.assertAlmostEqual(clf.bias, 0.0)
        self.assertAlmostEqual(clf.loss_history[0], math.log(2))

    def test_learns_a_separable_problem_and_loss_decreases(self):
        X = [(-2.0, 0.1), (-1.5, -0.2), (1.5, 0.3), (2.0, -0.1)]
        y = [0, 0, 1, 1]
        clf = LogisticRegression(0.5, 100).fit(X, y)
        self.assertEqual(clf.predict(X), y)
        self.assertLess(clf.loss_history[-1], clf.loss_history[0])

    def test_cannot_separate_identical_points(self):
        X = [(1.0, 1.0)] * 4
        y = [0, 1, 0, 1]
        clf = LogisticRegression(0.5, 50).fit(X, y)
        self.assertEqual(accuracy(y, clf.predict(X)), 0.5)

    def test_metrics(self):
        self.assertEqual(accuracy([0, 1, 1, 0], [0, 1, 0, 0]), 0.75)
        self.assertEqual(confusion([0, 1, 1, 0], [0, 1, 0, 1]),
                         {"tn": 1, "fp": 1, "fn": 1, "tp": 1})
        self.assertEqual(majority_baseline([1, 1, 0], [1, 0, 0, 0]), 0.25)
        self.assertEqual(majority_baseline([0, 1], [1, 0, 0, 0]), 0.75)

    def test_invalid_hyperparameters(self):
        with self.assertRaises(ValueError):
            LogisticRegression(0.0, 10)
        with self.assertRaises(ValueError):
            LogisticRegression(0.1, 0)


class RunTests(unittest.TestCase):
    def test_result_is_internally_consistent(self):
        res = run()
        c = res["test_confusion"]
        self.assertEqual(sum(c.values()), res["n_test"])
        self.assertEqual(res["test_errors"], c["fp"] + c["fn"])
        self.assertAlmostEqual(res["test_accuracy"], 1 - res["test_errors"] / res["n_test"], places=4)
        self.assertEqual(res["baseline_test_accuracy"], 0.5)


if __name__ == "__main__":
    unittest.main()
