"""h11: the EARLIER version of the pipeline that produced the committed summary.json.

It is the current pipeline with the previous de-duplication rule: the row that
appears LAST IN THE FILE wins (plain dict overwrite), instead of the row with
the latest ``updated_at``.

    python h11_old_pipeline.py --write    # (re)create cases/h11/artifact/output/summary.json
    python h11_old_pipeline.py            # print the old summary only
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ART = os.path.normpath(os.path.join(HERE, "..", "..", "cases", "h11", "artifact"))
sys.path.insert(0, ART)
sys.dont_write_bytecode = True

import pipeline  # noqa: E402


def dedupe_last_in_file(orders):
    latest = {}
    for order in orders:
        latest[order["order_id"]] = order      # old rule: later line overwrites
    return list(latest.values())


def old_run(input_path):
    rows = [pipeline.parse_row(r) for r in pipeline.read_orders(input_path)]
    return pipeline.summarise(pipeline.drop_excluded(dedupe_last_in_file(rows)))


if __name__ == "__main__":
    summary = old_run(os.path.join(ART, "data", "orders.csv"))
    print(json.dumps(summary, indent=2, sort_keys=True))
    if "--write" in sys.argv:
        pipeline.write_summary(summary, os.path.join(ART, "output", "summary.json"))
        print("written")
