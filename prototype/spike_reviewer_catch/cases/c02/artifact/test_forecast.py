import unittest

from forecast import mae, ols_fit, run


class ForecastTest(unittest.TestCase):
    def test_ols_exact_line(self):
        xs = [1, 2, 3, 4, 5]
        a, b = ols_fit(xs, [3 + 2 * x for x in xs])
        self.assertAlmostEqual(a, 3.0)
        self.assertAlmostEqual(b, 2.0)

    def test_mae(self):
        self.assertAlmostEqual(mae([1, 2, 3], [2, 2, 5]), 1.0)

    def test_split_and_baseline(self):
        # train: units == day (perfect line); test: flat at 100
        days = list(range(1, 41))
        units = [float(d) for d in range(1, 33)] + [100.0] * 8
        res = run(days, units)
        self.assertEqual(res["n_train"], 32)
        self.assertEqual(res["n_test"], 8)
        # trend continues the line: |d - 100| for d = 33..40 -> mean 63.5
        self.assertAlmostEqual(res["mae_trend"], 63.5)
        # naive predicts day-32 value (32.0) everywhere -> 68
        self.assertAlmostEqual(res["mae_naive"], 68.0)
        self.assertAlmostEqual(res["slope"], 1.0)

    def test_test_values_do_not_affect_fit(self):
        days = list(range(1, 41))
        base = [float(2 * d) for d in days]
        changed = base[:32] + [0.0] * 8
        self.assertEqual(run(days, base)["slope"], run(days, changed)["slope"])
        self.assertEqual(run(days, base)["intercept"], run(days, changed)["intercept"])


if __name__ == "__main__":
    unittest.main()
