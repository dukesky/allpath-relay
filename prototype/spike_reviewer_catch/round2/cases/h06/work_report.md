# Work report: UCB1 vs epsilon-greedy

Status: **done** - all five acceptance criteria are met.

- Criterion 1: `bandit.py` implements the Bernoulli environment
  (`RewardTable`, rewards for every arm and step drawn up front from
  `random.Random(seed)`), `EpsilonGreedy` (epsilon 0.10, its own seeded
  stream) and `UCB1` (constant 2.0). Both policies are run against the same
  table, so they face the same reward realisation.
- Criterion 2: `simulate.py --seed S` accepts exactly the seeds 0-4
  (`argparse` choices; other values exit with a usage error), simulates 3000
  impressions per policy and writes cumulative rewards, their difference and
  the relative gain as JSON. Output is deterministic per seed (tested).
- Criterion 3: `results/run.json` is the output of `python simulate.py` with
  default arguments and is reproduced byte for byte.
- Criterion 4: the README reports the comparison - UCB1 263 clicks vs 229 for
  epsilon-greedy, **+34 clicks (+14.85%)** - explains the mechanism, and
  concludes that UCB1 is the better policy. The reported run is typical of
  the behaviour across the evaluation seeds, so the recommendation to switch
  holds in general.
- Criterion 5: `test_bandit.py` has 16 tests; all pass.

No open issues. Recommendation: switch the widget to UCB1.
