import unittest

import config
import data
from context import ExperimentContext, build_context
from evaluate import accuracy, confusion, score
from knn import KNNClassifier
from tuning import candidates, select_k


class DataTests(unittest.TestCase):
    def setUp(self):
        self.points = data.make_dataset()
        self.splits = data.split(self.points)

    def test_sizes(self):
        self.assertEqual(len(self.points), 300)
        self.assertEqual({k: len(v[1]) for k, v in self.splits.items()},
                         {"train": 180, "val": 60, "test": 60})

    def test_splits_are_disjoint_and_cover_everything(self):
        seen = []
        for name in ("train", "val", "test"):
            X, y = self.splits[name]
            seen.extend(zip(X, y))
        self.assertEqual(len(set(seen)), 300)
        self.assertEqual(sorted(seen), sorted(self.points))

    def test_generation_is_deterministic(self):
        self.assertEqual(data.make_dataset(), self.points)
        self.assertNotEqual(data.make_dataset(seed=config.DATA_SEED + 1), self.points)

    def test_bad_split_sizes(self):
        with self.assertRaises(ValueError):
            data.split(self.points, n_train=100)


class KNNTests(unittest.TestCase):
    def test_nearest_neighbour(self):
        m = KNNClassifier(1).fit([(0, 0), (10, 10)], [0, 1])
        self.assertEqual(m.predict([(1, 1), (9, 8)]), [0, 1])

    def test_majority_vote(self):
        X = [(0, 0), (0, 1), (1, 0), (5, 5), (5, 6)]
        y = [1, 1, 0, 0, 0]
        self.assertEqual(KNNClassifier(3).fit(X, y).predict_one((0.2, 0.2)), 1)
        self.assertEqual(KNNClassifier(5).fit(X, y).predict_one((0.2, 0.2)), 0)

    def test_vote_tie_goes_to_smaller_label(self):
        X = [(0, 1), (0, -1), (3, 0), (-3, 0)]
        y = [1, 0, 1, 0]
        self.assertEqual(KNNClassifier(2).fit(X, y).predict_one((0, 0)), 0)
        self.assertEqual(KNNClassifier(4).fit(X, y).predict_one((0, 0)), 0)

    def test_distance_tie_uses_training_order(self):
        X = [(1, 0), (-1, 0)]
        self.assertEqual(KNNClassifier(1).fit(X, [1, 0]).predict_one((0, 0)), 1)
        self.assertEqual(KNNClassifier(1).fit(X, [0, 1]).predict_one((0, 0)), 0)

    def test_invalid_k(self):
        for bad in (0, -1, 2.5):
            with self.assertRaises(ValueError):
                KNNClassifier(bad)
        with self.assertRaises(ValueError):
            KNNClassifier(3).fit([(0, 0)], [0])


class EvaluateTests(unittest.TestCase):
    def test_accuracy_and_confusion(self):
        self.assertEqual(accuracy([0, 1, 1, 0], [0, 1, 0, 0]), 0.75)
        self.assertEqual(confusion([0, 1, 1, 0], [0, 1, 0, 0]),
                         {(0, 0): 2, (0, 1): 0, (1, 0): 1, (1, 1): 1})

    def test_context_starts_on_the_test_split(self):
        ctx = build_context()
        self.assertIs(ctx.active, ctx.splits["test"])
        model = KNNClassifier(1).fit(*ctx.train)
        self.assertEqual(score(ctx, model)["n"], 60)

    def test_score_reads_the_active_split(self):
        splits = {"train": ([(0, 0), (4, 4)], [0, 1]),
                  "val": ([(0, 1)], [0]),
                  "test": ([(4, 5), (0, 0.5)], [1, 1])}
        ctx = ExperimentContext(splits)
        model = KNNClassifier(1).fit(*ctx.train)
        self.assertEqual(score(ctx, model)["accuracy"], 0.5)
        ctx.activate("val")
        self.assertEqual(score(ctx, model)["accuracy"], 1.0)
        with self.assertRaises(KeyError):
            ctx.activate("holdout")


class TuningTests(unittest.TestCase):
    def test_candidates_filter(self):
        self.assertEqual(candidates((5, 1, 3, 3, 9), 5), [1, 3, 5])

    def test_select_k_prefers_smaller_k_on_ties(self):
        # every k classifies the single validation point correctly
        splits = {"train": ([(0, 0), (0, 1), (1, 0), (9, 9)], [0, 0, 0, 1]),
                  "val": ([(0.1, 0.1)], [0]),
                  "test": ([(9, 8)], [1])}
        ctx = ExperimentContext(splits)
        self.assertEqual(select_k(ctx, (3, 1)), 1)

    def test_select_k_on_real_data_is_in_grid(self):
        ctx = build_context()
        self.assertIn(select_k(ctx, config.K_GRID), config.K_GRID)


if __name__ == "__main__":
    unittest.main()
