"""Bernoulli bandit environment and the two policies under comparison.

Standard library only.  All randomness comes from ``random.Random`` instances
that are seeded explicitly, so a run is fully determined by its seed.
"""
import math
import random


class RewardTable:
    """Pre-drawn Bernoulli rewards: ``table[t][arm]`` is 0 or 1.

    Drawing the whole table up front means every policy faces exactly the same
    realisation of the environment for a given seed.
    """

    def __init__(self, means, horizon, seed):
        if not means:
            raise ValueError("need at least one arm")
        if any(not 0.0 <= m <= 1.0 for m in means):
            raise ValueError("arm means must be probabilities")
        if horizon < 1:
            raise ValueError("horizon must be positive")
        rng = random.Random(seed)
        self.means = tuple(means)
        self.horizon = horizon
        self._table = [[1 if rng.random() < m else 0 for m in means]
                       for _ in range(horizon)]

    @property
    def n_arms(self):
        return len(self.means)

    def reward(self, t, arm):
        return self._table[t][arm]

    def best_mean(self):
        return max(self.means)


class Policy:
    """Common bookkeeping: pull counts and running mean reward per arm."""

    name = "policy"

    def __init__(self, n_arms):
        self.n_arms = n_arms
        self.counts = [0] * n_arms
        self.values = [0.0] * n_arms
        self.t = 0

    def select(self):
        raise NotImplementedError

    def update(self, arm, reward):
        self.t += 1
        self.counts[arm] += 1
        n = self.counts[arm]
        self.values[arm] += (reward - self.values[arm]) / n

    def _greedy_arm(self):
        best = max(self.values)
        # ties -> lowest arm index
        return self.values.index(best)


class EpsilonGreedy(Policy):
    name = "epsilon_greedy"

    def __init__(self, n_arms, epsilon, seed):
        super().__init__(n_arms)
        if not 0.0 <= epsilon <= 1.0:
            raise ValueError("epsilon must be in [0, 1]")
        self.epsilon = epsilon
        self._rng = random.Random(seed)

    def select(self):
        if self._rng.random() < self.epsilon:
            return self._rng.randrange(self.n_arms)
        return self._greedy_arm()


class UCB1(Policy):
    name = "ucb1"

    def __init__(self, n_arms, exploration=2.0):
        super().__init__(n_arms)
        if exploration <= 0:
            raise ValueError("exploration must be positive")
        self.exploration = exploration

    def select(self):
        # play every arm once first
        for arm, n in enumerate(self.counts):
            if n == 0:
                return arm
        log_t = math.log(self.t)
        best_arm, best_score = 0, float("-inf")
        for arm in range(self.n_arms):
            bonus = math.sqrt(self.exploration * log_t / self.counts[arm])
            score = self.values[arm] + bonus
            if score > best_score:      # strict: ties -> lowest arm index
                best_arm, best_score = arm, score
        return best_arm


def run_policy(policy, table):
    """Play ``policy`` against ``table``; returns a summary dict."""
    total = 0
    for t in range(table.horizon):
        arm = policy.select()
        reward = table.reward(t, arm)
        policy.update(arm, reward)
        total += reward
    expected_best = table.best_mean() * table.horizon
    pulls_best = policy.counts[table.means.index(table.best_mean())]
    return {
        "policy": policy.name,
        "cumulative_reward": total,
        "mean_reward": round(total / table.horizon, 4),
        "regret_vs_best_arm": round(expected_best - total, 2),
        "best_arm_share": round(pulls_best / table.horizon, 4),
    }
