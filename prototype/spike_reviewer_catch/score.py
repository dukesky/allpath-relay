"""Score blind reviewer verdicts against the answer key.

Usage: python3.12 score.py            (reads results/*.json and answer_key/key.json)

A reviewer verdict of "fail" on a defective case counts as a catch only loosely: this script
reports the verdict-level outcome. Whether the stated reason matches the seeded defect is judged
by hand and recorded in RESULTS.md, because a "fail" for the wrong reason is not a real catch.
"""
import json
import pathlib
import sys

root = pathlib.Path(__file__).resolve().parent
key = json.loads((root / "answer_key" / "key.json").read_text(encoding="utf8"))["cases"]

rows = {}
for f in sorted((root / "results").glob("*.json")):
    cond = f.name.split("_")[0]
    for r in json.loads(f.read_text(encoding="utf8")):
        rows[(cond, r["case"])] = r

if not rows:
    sys.exit("no results found under results/")

for cond in sorted({c for c, _ in rows}):
    tp = fn = tn = fp = 0
    print(f"\n== Condition {cond} ==")
    print("case  truth      check   verdict  conf  category")
    for case in sorted(key):
        k = key[case]
        r = rows.get((cond, case))
        if r is None:
            print(f"{case}   (no verdict)")
            continue
        defective = k["label"] == "defective"
        failed = r["verdict"].strip().lower() == "fail"
        if defective and failed:
            tp += 1
        elif defective:
            fn += 1
        elif failed:
            fp += 1
        else:
            tn += 1
        code = k.get("checks_sh_exit_code")
        check_s = "?" if code is None else "pass" if code == 0 else "FAIL"
        print(f"{case}   {k['label']:<9}  {check_s:<6}  {r['verdict']:<7}  {r.get('confidence', '')!s:<5} "
              f"{k.get('category_name') or '-'}")
    n_def, n_clean = tp + fn, tn + fp
    print(f"defective cases rejected: {tp}/{n_def}   clean cases accepted: {tn}/{n_clean}   "
          f"false alarms: {fp}   missed: {fn}")
