import unittest

import config
import series
from models import DampedHolt, Holt, build, rolling_mae
from search import candidates, sample_params, tune


class SeriesTests(unittest.TestCase):
    def test_length_and_determinism(self):
        values = series.make_series()
        self.assertEqual(len(values), 120)
        self.assertEqual(values, series.make_series())
        other = dict(config.DATA, seed=config.DATA["seed"] + 1)
        self.assertNotEqual(values, series.make_series(other))

    def test_trend_is_present(self):
        values = series.make_series()
        first = sum(values[:12]) / 12
        last = sum(values[-12:]) / 12
        self.assertAlmostEqual(last - first, 1.5 * 108, delta=8.0)

    def test_split_is_chronological_and_disjoint(self):
        values = series.make_series()
        parts = series.split(values)
        self.assertEqual([len(parts[k]) for k in ("train", "val", "test")], [84, 18, 18])
        self.assertEqual(parts["train"] + parts["val"] + parts["test"], values)

    def test_split_rejects_bad_sizes(self):
        with self.assertRaises(ValueError):
            series.split([1.0] * 10)


class ModelTests(unittest.TestCase):
    def test_holt_tracks_a_noise_free_line_exactly(self):
        line = [10.0 + 2.0 * t for t in range(30)]
        self.assertAlmostEqual(rolling_mae(Holt(0.5, 0.3), line[:20], line[20:]), 0.0, places=9)

    def test_holt_update_by_hand(self):
        m = Holt(0.5, 0.5)
        m.start(10.0, 12.0)                 # level 12, trend 2
        self.assertEqual(m.forecast(), 14.0)
        m.update(16.0)                      # level = .5*16 + .5*14 = 15; trend = .5*3 + .5*2 = 2.5
        self.assertEqual((m.level, m.trend), (15.0, 2.5))
        self.assertEqual(m.forecast(), 17.5)

    def test_damped_update_by_hand(self):
        m = DampedHolt(0.5, 0.5, 0.8)
        m.start(10.0, 12.0)                 # level 12, trend 2
        self.assertAlmostEqual(m.forecast(), 13.6)
        m.update(16.0)                      # level = 8 + .5*13.6 = 14.8; trend = .5*2.8 + .5*1.6 = 2.2
        self.assertAlmostEqual(m.level, 14.8)
        self.assertAlmostEqual(m.trend, 2.2)

    def test_phi_one_equals_holt(self):
        values = series.make_series()
        parts = series.split(values)
        a = rolling_mae(Holt(0.4, 0.2), parts["train"], parts["val"])
        b = rolling_mae(DampedHolt(0.4, 0.2, 1.0), parts["train"], parts["val"])
        self.assertAlmostEqual(a, b, places=12)

    def test_parameter_validation(self):
        for bad in ((0.0, 0.2), (1.2, 0.2), (0.5, 0.0), (0.5, -0.1)):
            with self.subTest(params=bad):
                with self.assertRaises(ValueError):
                    Holt(*bad)
        with self.assertRaises(ValueError):
            DampedHolt(0.5, 0.2, 1.1)

    def test_rolling_mae_input_checks(self):
        with self.assertRaises(ValueError):
            rolling_mae(Holt(0.5, 0.5), [1.0], [2.0])
        with self.assertRaises(ValueError):
            rolling_mae(Holt(0.5, 0.5), [1.0, 2.0], [])

    def test_build(self):
        self.assertIsInstance(build("holt", {"alpha": 0.3, "beta": 0.1}), Holt)
        self.assertIsInstance(build("damped_holt", {"alpha": 0.3, "beta": 0.1, "phi": 0.9}),
                              DampedHolt)


class SearchTests(unittest.TestCase):
    def test_samples_stay_inside_the_space(self):
        for method in config.METHODS:
            space = method["search"]["space"]
            for params in candidates(method):
                self.assertEqual(tuple(params), method["params"])
                for name, value in params.items():
                    low, high = space[name]
                    self.assertTrue(low <= value <= high, (name, value))

    def test_candidates_are_deterministic(self):
        for method in config.METHODS:
            self.assertEqual(candidates(method), candidates(method))

    def test_shared_search_settings(self):
        base, cand = config.BASELINE["search"], config.CANDIDATE["search"]
        self.assertEqual(base["strategy"], cand["strategy"])
        self.assertEqual(base["seed"], cand["seed"])
        for name in ("alpha", "beta"):
            self.assertEqual(base["space"][name], cand["space"][name])
        self.assertEqual(set(cand["space"]) - set(base["space"]), {"phi"})

    def test_tune_returns_the_best_candidate(self):
        parts = series.split(series.make_series())
        for method in config.METHODS:
            params, mae = tune(method, parts["train"], parts["val"])
            scores = [rolling_mae(build(method["name"], p), parts["train"], parts["val"])
                      for p in candidates(method)]
            self.assertAlmostEqual(mae, min(scores), places=12)
            self.assertIn(params, candidates(method))

    def test_sample_params_order(self):
        import random
        rng = random.Random(0)
        params = sample_params(rng, ("alpha", "beta"), {"alpha": (0.1, 0.2), "beta": (0.3, 0.4)})
        self.assertEqual(list(params), ["alpha", "beta"])


if __name__ == "__main__":
    unittest.main()
