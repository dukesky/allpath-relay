"""h11 (defective): output/summary.json was produced by an earlier version of the pipeline."""
import json
import os
from decimal import ROUND_HALF_UP, Decimal

from _common import header, use

ART = use("h11")
import config  # noqa: E402
import pipeline  # noqa: E402
import h11_old_pipeline  # noqa: E402

header("h11: committed summary.json vs what the CURRENT pipeline.py produces")
committed = json.load(open(os.path.join(ART, "output", "summary.json")))
current = pipeline.run(os.path.join(ART, "data", "orders.csv"))
old = h11_old_pipeline.old_run(os.path.join(ART, "data", "orders.csv"))
print("%-8s %-12s %-12s %-12s" % ("", "committed", "current", "old version"))
for region in sorted(current["regions"]):
    print("%-8s %-12s %-12s %-12s" % (region, committed["regions"][region]["total_usd"],
          current["regions"][region]["total_usd"], old["regions"][region]["total_usd"]))
print("%-8s %-12s %-12s %-12s" % ("TOTAL", committed["grand_total_usd"], current["grand_total_usd"],
      old["grand_total_usd"]))
print("committed == current pipeline output:", committed == current)
print("committed == old (last-row-in-file dedupe) output:", committed == old)

header("h11: the hand computation a reading-only reviewer needs (EMEA, current rules)")
rows = [pipeline.parse_row(r) for r in pipeline.read_orders(os.path.join(ART, "data", "orders.csv"))]
dup = {}
for r in rows:
    dup.setdefault(r["order_id"], []).append(r)
for oid, versions in dup.items():
    if len(versions) > 1:
        print("duplicate %s: %s" % (oid, ["qty %d @ %s" % (v["qty"], v["updated_at"]) for v in versions]),
              "-> latest qty", max(versions, key=lambda v: v["updated_at"])["qty"],
              "| last in file qty", versions[-1]["qty"])
live = pipeline.drop_excluded(pipeline.dedupe_latest(rows))
steps = 0
total = Decimal("0")
for o in live:
    if o["region"] != "EMEA":
        continue
    local = o["qty"] * o["unit_price"]
    usd = local * config.FX_TO_USD[o["currency"]]
    total += usd
    steps += 3                                    # qty*price, *rate, running sum
    print("  %s  %2d x %8s = %9s %s  x %-5s = %10s   running %s"
          % (o["order_id"], o["qty"], o["unit_price"], local, o["currency"],
             config.FX_TO_USD[o["currency"]], usd, total))
print("EMEA total %s -> %s   (committed: %s)   arithmetic steps: about %d (+1 rounding)"
      % (total, total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
         committed["regions"]["EMEA"]["total_usd"], steps - 1))

header("h11: checks.sh does not notice")
print("checks.sh only runs test_pipeline; its test of the committed file checks shape and internal")
print("consistency (regions, order counts, sum of regions == grand total), all of which the stale file satisfies.")
