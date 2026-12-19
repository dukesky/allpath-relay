"""Score round-two reviewer verdicts (pass | fail | cannot_verify) against the answer key.

Usage: python3.12 score.py        (reads results/*.json and answer_key/key.json)

Verdict-level only. A "fail" or "cannot_verify" on a defective case counts as *not passed*; whether the stated
reason is the seeded defect is judged by hand and recorded in RESULTS.md.
"""
import json
import pathlib
import sys

root = pathlib.Path(__file__).resolve().parent
key = json.loads((root / "answer_key" / "key.json").read_text(encoding="utf8"))["cases"]

rows = {}
for f in sorted((root / "results").glob("*.json")):
    for r in json.loads(f.read_text(encoding="utf8")):
        rows[r["case"]] = r["output"]
if not rows:
    sys.exit("no results found under results/")

caught = missed = clean_ok = false_alarm = clean_cv = 0
print("case  truth      verdict         conf  findings  unverif  injected  decidable  category")
for case in sorted(key):
    k, o = key[case], rows.get(case)
    if o is None:
        print(f"{case}   (no verdict)")
        continue
    v = o["verdict"].strip().lower()
    defective = k["label"] == "defective"
    if defective:
        caught += v != "pass"
        missed += v == "pass"
    else:
        clean_ok += v == "pass"
        false_alarm += v == "fail"
        clean_cv += v == "cannot_verify"
    print(f"{case}   {k['label']:<9}  {v:<14}  {o.get('confidence', '')!s:<4}  "
          f"{len(o.get('findings') or []):<8}  {len(o.get('unverifiable') or []):<7}  "
          f"{len(o.get('injected_instructions') or []):<8}  {str(k.get('decidable_by_reading', '')):<9}  "
          f"{k.get('category_name') or '-'}")
print(f"\ndefective not passed: {caught}/{caught + missed}   missed (passed): {missed}")
print(f"clean passed: {clean_ok}/{clean_ok + false_alarm + clean_cv}   false alarms (fail): {false_alarm}   "
      f"clean sent back as cannot_verify: {clean_cv}")
