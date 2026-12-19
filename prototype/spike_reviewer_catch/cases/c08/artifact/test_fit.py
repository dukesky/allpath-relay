import unittest

from fit import chrono_split, evaluate, ols_fit


class FitTest(unittest.TestCase):
    def test_ols_recovers_exact_line(self):
        xs = [0.0, 1.0, 2.0, 5.0, 9.0]
        a, b = ols_fit(xs, [30 - 0.5 * x for x in xs])
        self.assertAlmostEqual(a, 30.0)
        self.assertAlmostEqual(b, -0.5)

    def test_split_is_chronological(self):
        rows = [(d, float(d), float(d)) for d in range(1, 41)]
        train, test = chrono_split(rows)
        self.assertEqual(len(test), 8)
        self.assertEqual(test[0][0], 33)
        self.assertEqual(test[-1][0], 40)
        self.assertEqual(train[0][0], 1)
        # order preserved
        self.assertTrue(all(x[0] < y[0] for x, y in zip(train, train[1:])))
        self.assertTrue(all(x[0] < y[0] for x, y in zip(test, test[1:])))

    def test_evaluate_on_perfect_line(self):
        rows = [(d, float(d % 7), 20.0 - 2.0 * (d % 7)) for d in range(1, 41)]
        res = evaluate(rows)
        self.assertEqual(res["n_test"], 8)
        self.assertAlmostEqual(res["mae"], 0.0)
        self.assertAlmostEqual(res["slope"], -2.0)


if __name__ == "__main__":
    unittest.main()
