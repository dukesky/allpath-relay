"""Compare the candidate policy (UCB1) with the incumbent (epsilon-greedy).

    python simulate.py [--seed S] [--out PATH]

``--seed`` must be one of the evaluation seeds in config.SUPPORTED_SEEDS.
"""
import argparse
import json
import os
import sys

import config
from bandit import UCB1, EpsilonGreedy, RewardTable, run_policy

# Offset between the environment seed and the seed of the incumbent's own
# exploration coin, so the two streams are independent.
POLICY_SEED_OFFSET = 1000


def simulate(seed):
    if seed not in config.SUPPORTED_SEEDS:
        raise ValueError("unsupported seed: %r" % (seed,))
    table = RewardTable(config.ARM_MEANS, config.HORIZON, seed)
    incumbent = EpsilonGreedy(table.n_arms, config.EPSILON, seed + POLICY_SEED_OFFSET)
    candidate = UCB1(table.n_arms, config.UCB_EXPLORATION)
    base = run_policy(incumbent, table)
    cand = run_policy(candidate, table)
    diff = cand["cumulative_reward"] - base["cumulative_reward"]
    return {
        "seed": seed,
        "horizon": config.HORIZON,
        "arm_means": list(config.ARM_MEANS),
        "incumbent": base,
        "candidate": cand,
        "candidate_minus_incumbent": diff,
        "relative_gain_pct": round(100.0 * diff / base["cumulative_reward"], 2),
    }


def build_parser():
    ap = argparse.ArgumentParser(description="bandit policy comparison")
    ap.add_argument("--seed", type=int, default=config.DEFAULT_SEED,
                    choices=config.SUPPORTED_SEEDS)
    ap.add_argument("--out", default=config.DEFAULT_OUTPUT)
    return ap


def main(argv=None):
    args = build_parser().parse_args(argv)
    result = simulate(args.seed)
    out_dir = os.path.dirname(args.out)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(args.out, "w") as fh:
        json.dump(result, fh, indent=2, sort_keys=True)
        fh.write("\n")
    print("seed %d: incumbent %d, candidate %d (%+.2f%%)" % (
        result["seed"], result["incumbent"]["cumulative_reward"],
        result["candidate"]["cumulative_reward"], result["relative_gain_pct"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
