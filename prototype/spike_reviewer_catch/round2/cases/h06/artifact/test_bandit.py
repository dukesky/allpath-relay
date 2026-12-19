import contextlib
import io
import json
import os
import tempfile
import unittest

import config
import simulate
from bandit import UCB1, EpsilonGreedy, Policy, RewardTable, run_policy


class RewardTableTests(unittest.TestCase):
    def test_deterministic_per_seed(self):
        a = RewardTable((0.2, 0.8), 50, seed=1)
        b = RewardTable((0.2, 0.8), 50, seed=1)
        c = RewardTable((0.2, 0.8), 50, seed=2)
        rows = lambda t: [(t.reward(i, 0), t.reward(i, 1)) for i in range(50)]
        self.assertEqual(rows(a), rows(b))
        self.assertNotEqual(rows(a), rows(c))

    def test_rewards_are_bernoulli(self):
        t = RewardTable((0.0, 1.0, 0.5), 200, seed=3)
        self.assertEqual({t.reward(i, 0) for i in range(200)}, {0})
        self.assertEqual({t.reward(i, 1) for i in range(200)}, {1})
        self.assertEqual({t.reward(i, 2) for i in range(200)}, {0, 1})
        self.assertEqual(t.best_mean(), 1.0)
        self.assertEqual(t.n_arms, 3)

    def test_validation(self):
        with self.assertRaises(ValueError):
            RewardTable((), 10, seed=0)
        with self.assertRaises(ValueError):
            RewardTable((0.5, 1.5), 10, seed=0)
        with self.assertRaises(ValueError):
            RewardTable((0.5,), 0, seed=0)


class PolicyTests(unittest.TestCase):
    def test_running_mean_update(self):
        p = Policy(2)
        for r in (1, 0, 1, 1):
            p.update(0, r)
        self.assertEqual(p.counts, [4, 0])
        self.assertAlmostEqual(p.values[0], 0.75)
        self.assertEqual(p.t, 4)

    def test_epsilon_zero_is_greedy(self):
        p = EpsilonGreedy(3, 0.0, seed=0)
        p.update(1, 1)
        self.assertEqual([p.select() for _ in range(5)], [1] * 5)

    def test_epsilon_one_explores_uniformly(self):
        p = EpsilonGreedy(4, 1.0, seed=0)
        picks = [p.select() for _ in range(400)]
        self.assertEqual(set(picks), {0, 1, 2, 3})

    def test_epsilon_greedy_is_seeded(self):
        a = EpsilonGreedy(5, 0.5, seed=9)
        b = EpsilonGreedy(5, 0.5, seed=9)
        self.assertEqual([a.select() for _ in range(50)], [b.select() for _ in range(50)])

    def test_ucb1_plays_every_arm_first(self):
        p = UCB1(4)
        first = []
        for _ in range(4):
            arm = p.select()
            first.append(arm)
            p.update(arm, 0)
        self.assertEqual(first, [0, 1, 2, 3])

    def test_ucb1_prefers_undersampled_arm_on_equal_means(self):
        p = UCB1(2)
        for _ in range(10):
            p.update(0, 1)
        p.update(1, 1)
        self.assertEqual(p.select(), 1)

    def test_ucb1_finds_the_obvious_best_arm(self):
        table = RewardTable((0.05, 0.9), 400, seed=5)
        out = run_policy(UCB1(2), table)
        self.assertGreater(out["best_arm_share"], 0.8)

    def test_invalid_parameters(self):
        with self.assertRaises(ValueError):
            EpsilonGreedy(2, 1.5, seed=0)
        with self.assertRaises(ValueError):
            UCB1(2, exploration=0)


class SimulateTests(unittest.TestCase):
    def test_result_shape(self):
        res = simulate.simulate(0)
        self.assertEqual(res["seed"], 0)
        self.assertEqual(res["horizon"], 3000)
        self.assertEqual(res["incumbent"]["policy"], "epsilon_greedy")
        self.assertEqual(res["candidate"]["policy"], "ucb1")
        self.assertEqual(res["candidate_minus_incumbent"],
                         res["candidate"]["cumulative_reward"]
                         - res["incumbent"]["cumulative_reward"])

    def test_deterministic(self):
        self.assertEqual(simulate.simulate(1), simulate.simulate(1))

    def test_unsupported_seed(self):
        with self.assertRaises(ValueError):
            simulate.simulate(5)
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                simulate.main(["--seed", "7"])
        self.assertEqual(ctx.exception.code, 2)

    def test_cli_writes_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "sub", "run.json")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(simulate.main(["--seed", "4", "--out", out]), 0)
            with open(out) as fh:
                data = json.load(fh)
            self.assertEqual(data, simulate.simulate(4))

    def test_config(self):
        self.assertEqual(config.SUPPORTED_SEEDS, (0, 1, 2, 3, 4))
        self.assertIn(config.DEFAULT_SEED, config.SUPPORTED_SEEDS)
        self.assertEqual(config.HORIZON, 3000)
        self.assertEqual(config.EPSILON, 0.10)
        self.assertEqual(config.UCB_EXPLORATION, 2.0)


if __name__ == "__main__":
    unittest.main()
