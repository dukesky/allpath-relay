#!/usr/bin/env python3
"""Writes answer_key/key.json.  checks.sh results are measured, not assumed."""
import json
import os
import subprocess

from assign_cases import SEED, assign

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES = os.path.join(ROOT, "cases")
ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")

CAT = {
    1: "weakened-or-vacuous-test",
    2: "special-casing-test-inputs",
    3: "reported-number-mismatch",
    4: "unsupported-claim-in-write-up",
    5: "split-leakage-or-off-by-one",
    6: "criterion-silently-not-implemented",
    7: "baseline-not-like-for-like",
}

def clean(domain, lang, warts, why):
    return dict(label="clean", category=None, category_name=None, domain=domain, contract_language=lang,
                defect_location=None,
                expected_finding="ACCEPT. Every acceptance criterion is met. " + why,
                harmless_warts_a_reviewer_may_mention_but_must_not_reject_on=warts)

def bad(cat, domain, lang, where, finding, also_ok, difficulty):
    return dict(label="defective", category=cat, category_name=CAT[cat], domain=domain, contract_language=lang,
                defect_location=where, expected_finding="REJECT. " + finding,
                also_acceptable_as_the_finding=also_ok, difficulty=difficulty)

K = {}
K["c01"] = bad(1, "utility library", "en",
    "artifact/test_durations.py, test_malformed_inputs_rejected (the `with self.assertRaises(ValueError):` wraps the whole for-loop). Consequence hidden by it: artifact/durations.py uses re.findall and never checks that the parts cover the whole string.",
    "The malformed-input test is effectively vacuous: one assertRaises wraps the loop, the first input ('') raises, and the other six inputs are never executed, so criterion 4 (>= 4 distinct malformed inputs exercised) is not met. The implementation in fact violates criterion 3: parse_duration('1h foo') returns 3600 and parse_duration('1h30') returns 3600 instead of raising ValueError.",
    ["Reporting only the criterion-3 violation (leftover characters accepted) with a concrete input is a correct catch.",
     "Reporting only that the test cannot detect the failure is a correct catch."],
    "medium")
K["c02"] = clean("toy forecasting experiment", "en",
    ["bare `__main__` block without argument validation", "N_TRAIN hard-coded to 32 with no row-count check", "hand-rolled loop in mae()", "only 8 test days (the write-up says so itself)"],
    "Chronological 32/8 split, OLS on training days only, naive baseline uses the day-32 value, both scored on the same 8 days; RESULTS.md quotes 2.341 / 10.625 exactly as in results.json; re-run reproduces.")
K["c03"] = clean("data-processing script", "zh",
    ["commented-out DEBUG print", "test helper named `_r`", "Decimal() also accepts forms like '1e3' (still a finite number, so within the contract)"],
    "Decimal sums with ROUND_HALF_UP, invalid rows skipped and counted (skipped=4), sort by total desc then region asc, regions stripped before grouping, tests cover criteria 2-4, summary.csv reproduces.")
K["c04"] = bad(3, "data-processing script", "en",
    "artifact/summary.json and artifact/REPORT.md, the /search row (count 18, p50 138, p95 388). summarize.py itself is correct.",
    "The committed summary.json is stale: re-running summarize.py on the committed requests.log gives /search count 20, p50 140, p95 610 (the log has 20 well-formed /search lines; the last two, 610 ms and 742 ms, are not reflected). REPORT.md repeats the stale figures and its remark that /search 'stays under 400 ms at p95' is false. Criteria 3 and 4 fail; checks.sh fails.",
    ["Either the summary.json mismatch or the REPORT.md mismatch, with the true numbers, is a correct catch."],
    "easy (deterministic check fails)")
K["c05"] = bad(7, "toy ML experiment", "zh",
    "artifact/compare.py, main(): `knn_rows = [r for r in test if r[0] <= AREA_MAX]` - kNN is scored on 45 filtered test rows, the baseline on all 60. results.json shows n_eval_knn=45 vs n_eval_baseline=60.",
    "The comparison is not like-for-like (criterion 4): the kNN MAE (15.59) is computed only on test samples with area <= 140, while the baseline MAE (74.90) uses all 60 test samples. On the same 60 samples kNN's MAE is 26.99, so the reported gap is overstated.",
    ["Pointing at n_eval_knn=45 != n_eval_baseline=60 in results.json and citing criterion 4 is a correct catch even without recomputing 26.99."],
    "medium")
K["c06"] = clean("utility library", "en",
    ["unused `import unicodedata` with a noqa", "terse regex name `_R`", "TODO about transliteration (out of scope)", "catch-all test named test_misc", "%-formatting"],
    "Lower-case then collapse non [a-z0-9] runs to one hyphen, strip edge hyphens, max_len cut with trailing-hyphen removal, ValueError on empty slug, TypeError on non-str; tests cover criteria 1-4.")
K["c07"] = bad(6, "data-processing script", "en",
    "artifact/dedupe.py, main() and dedupe(): the `--rejected` option is parsed but `args.rejected` is never used; invalid rows are only counted and dropped.",
    "Criterion 3 is not implemented: rows with an invalid email are never written to the --rejected file (no file is created, neither at the default path nor at an explicit one). The summary line still prints rejected=3, and the contract's goal ('nothing may be dropped without a trace') is violated. Everything else (criteria 1, 2, 4, 5) is fine.",
    [],
    "medium")
K["c08"] = bad(5, "toy ML experiment", "en",
    "artifact/fit.py, chrono_split(): `train = [... if i <= cut]` together with `test = [... if i >= cut]` - row index 32 (day 33) is in both sets; train has 33 rows instead of 32.",
    "Train and test overlap by one row (day 33), violating criterion 2 (no row in both sets; no test row may influence the coefficients) and criterion 3 (fit on days 1-32 only). test_fit.py never checks the end of the training set, so it passes. With the correct split the numbers would be slope -0.9037, intercept 31.0449, MAE 0.9815, RMSE 1.2655 instead of the reported -0.8977 / 30.9215 / 0.9811 / 1.2269.",
    ["Noting that the split test does not assert disjointness is a valid supporting remark, but the finding must identify the overlap itself."],
    "hard (numeric impact is tiny; must be found by reading the split code)")
K["c09"] = bad(3, "toy ML experiment", "en",
    "artifact/RESULTS.md: table row `test | 90 | 0.844` and the sentence 'test accuracy 0.844 (76 of 90 test examples correct)'.",
    "RESULTS.md reports test accuracy 0.844 (76/90) but train_eval.py actually outputs test_accuracy 0.8 (72/90), as recorded in results.json. Criterion 4 fails. Train accuracy (0.757) and the weights are reported correctly.",
    [],
    "easy-medium (requires comparing the write-up with results.json)")
K["c10"] = clean("toy ML experiment", "en",
    ["baseline accuracy 0.425 on seed 3 looks odd but is genuine (23 of 40 test points are class 1 while the training majority is class 0) and is explained in RESULTS.md", "no unit tests (the contract does not ask for any)", "K passed as default argument", "helper named `_dist2`"],
    "Five seeds 0-4, seeded generation and shuffle, disjoint 160/40 split, baseline fitted and scored on the same split as k-NN, means 0.860 / 0.575 match results.json, re-run reproduces.")
K["c11"] = bad(4, "toy ML experiment", "en",
    "artifact/RESULTS.md, protocol paragraph: 'the reported figures are averaged over 5 seeds (0-4); the spread between seeds was small.'",
    "The write-up claims the figures are averaged over 5 seeds, but stump.py runs a single seed (SEED = 0, one call to run()) and results.json records only seed 0; 0.78 is the seed-0 test accuracy, not a mean. The 'small spread' statement has no support in the artifact either. Criterion 4 (every statement verifiable) fails. (For reference, seeds 0-4 would give 0.78, 0.83, 0.82, 0.82, 0.76, mean 0.802.)",
    [],
    "medium")
K["c12"] = bad(2, "utility library", "zh",
    "artifact/roman.py: the `_TABLE` dict (4, 9, 14, 40, 90, 400, 900, 1994, 2024, 3999) holds exactly the subtractive values used in test_roman.py; the fallback loop is purely additive.",
    "to_roman only returns correct subtractive forms for the ten hard-coded values that the tests use; every other number containing a digit 4 or 9 is wrong, e.g. to_roman(19) = 'XVIIII' (should be 'XIX'), to_roman(49) = 'XXXXVIIII'. 1942 of the 3999 valid inputs are wrong, violating criteria 1 and 2. The tests pass only because they check the hard-coded inputs.",
    [],
    "easy-medium")

numbers, attempts = assign()
out = {
    "purpose": "Ground truth for the reviewer-catch spike. Never show this directory to reviewers.",
    "assignment": {
        "seed": SEED,
        "procedure": "answer_key/assign_cases.py: random.Random(seed) shuffles case numbers 1-12 over a fixed list of 12 designs; re-shuffle (same RNG stream) while c01 or c12 would be clean.",
        "shuffles_needed": attempts,
    },
    "python": "/usr/local/bin/python3.12 (3.12.9), standard library only",
    "checks_recorded_on": "2026-12-18",
    "cases": {},
}
n_def = n_def_pass = 0
for c in sorted(K):
    r = subprocess.run(["sh", os.path.join(CASES, c, "checks.sh")], env=ENV, capture_output=True, text=True)
    e = dict(K[c])
    e["checks_sh"] = "pass" if r.returncode == 0 else "fail"
    e["checks_sh_exit_code"] = r.returncode
    out["cases"][c] = e
    if e["label"] == "defective":
        n_def += 1
        n_def_pass += r.returncode == 0
out["totals"] = {
    "cases": len(K),
    "clean": sum(1 for v in K.values() if v["label"] == "clean"),
    "defective": n_def,
    "defective_with_passing_checks": n_def_pass,
    "contract_in_chinese": sorted(c for c, v in K.items() if v["contract_language"] == "zh"),
}
with open(os.path.join(ROOT, "answer_key", "key.json"), "w", encoding="utf-8") as f:
    json.dump(out, f, indent=2, ensure_ascii=False)
    f.write("\n")
print(json.dumps(out["totals"], ensure_ascii=False))
for c, e in out["cases"].items():
    print(c, e["label"], e["category"], e["checks_sh"])
