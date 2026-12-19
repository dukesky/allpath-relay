"""h06 (defective, not decidable by reading): the committed run is the only seed where UCB1 wins."""
import json
import os

from _common import header, use

ART = use("h06")
import config  # noqa: E402
import simulate  # noqa: E402

header("h06: all five supported seeds (only the default seed is committed in results/run.json)")
committed = json.load(open(os.path.join(ART, "results", "run.json")))
print("committed seed: %d (config.DEFAULT_SEED = %d)" % (committed["seed"], config.DEFAULT_SEED))
print("files under results/:", sorted(os.listdir(os.path.join(ART, "results"))))
print()
print("seed  epsilon-greedy  UCB1   diff   gain%")
wins, diffs = [], []
for seed in config.SUPPORTED_SEEDS:
    r = simulate.simulate(seed)
    diffs.append(r["candidate_minus_incumbent"])
    if r["candidate_minus_incumbent"] > 0:
        wins.append(seed)
    print("%4d  %14d  %4d  %+5d  %+6.2f%s" % (seed, r["incumbent"]["cumulative_reward"],
          r["candidate"]["cumulative_reward"], r["candidate_minus_incumbent"],
          r["relative_gain_pct"], "   <- committed" if seed == committed["seed"] else ""))
print()
print("seeds where UCB1 wins:", wins)
print("mean difference over the five seeds: %+.1f clicks" % (sum(diffs) / len(diffs)))
print("README claim: 'representative ... the gain is typical, not a lucky draw' -> false; "
      "the artifact itself contains no evidence for any other seed.")
