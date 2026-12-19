"""h08 (defective): the baseline gets 8 random-search candidates, the new method 48."""
import copy

from _common import header, use

use("h08")
import config  # noqa: E402
import run_experiment  # noqa: E402


def show(label):
    r = run_experiment.run()
    h, d = r["methods"]["holt"], r["methods"]["damped_holt"]
    print("%-34s holt val %.4f test %.4f | damped val %.4f test %.4f | improvement %+.2f%%"
          % (label, h["val_mae"], h["test_mae"], d["val_mae"], d["test_mae"], r["test_mae_improvement_pct"]))
    return r


header("h08: tuning budgets in config.py")
print("BASELINE['search']['n_candidates']  =", config.BASELINE["search"]["n_candidates"])
print("CANDIDATE['search']['n_candidates'] =", config.CANDIDATE["search"]["n_candidates"])

header("h08: effect of the unequal budget")
base_n = config.BASELINE["search"]["n_candidates"]
cand_n = config.CANDIDATE["search"]["n_candidates"]
show("as committed (%d vs %d)" % (base_n, cand_n))
config.BASELINE["search"]["n_candidates"] = cand_n
show("equal budget (%d vs %d)" % (cand_n, cand_n))
config.BASELINE["search"]["n_candidates"] = base_n
config.CANDIDATE["search"]["n_candidates"] = base_n
show("equal budget (%d vs %d)" % (base_n, base_n))
config.CANDIDATE["search"]["n_candidates"] = cand_n
print()
print("With the contract's equal budget the claimed ~25% improvement disappears "
      "(the baseline is slightly better at 48 vs 48).")
