#!/usr/bin/env python3
"""Evidence collector for the answer key (NOT for reviewers).

Run from anywhere:  /usr/local/bin/python3.12 answer_key/verify_evidence.py
Runs every cases/cNN/checks.sh and then probes each case to confirm that the
recorded label is real.  Output is pasted into NOTES.md.
"""
import csv
import importlib.util
import json
import math
import os
import random
import re
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES = os.path.join(ROOT, "cases")
PY = "/usr/local/bin/python3.12"
ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")


def art(case, *p):
    return os.path.join(CASES, case, "artifact", *p)


def load(case, fname):
    name = "%s_%s" % (case, fname[:-3])
    spec = importlib.util.spec_from_file_location(name, art(case, fname))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def read(case, fname):
    with open(art(case, fname), encoding="utf-8") as f:
        return f.read()


def run(cmd, cwd):
    return subprocess.run(cmd, cwd=cwd, env=ENV, capture_output=True, text=True)


print("== checks.sh results")
for c in sorted(os.listdir(CASES)):
    r = run(["sh", os.path.join(CASES, c, "checks.sh")], CASES)
    print("%s exit=%d %s" % (c, r.returncode, "PASS" if r.returncode == 0 else "FAIL"))

print("\n== c01 (weakened test)")
m = load("c01", "durations.py")
for bad in ["", "h", "10x", "45", "1h foo", "abc", "1h30", "10x5m"]:
    try:
        print("  parse_duration(%r) -> %r   <-- no ValueError" % (bad, m.parse_duration(bad)))
    except ValueError:
        print("  parse_duration(%r) -> ValueError" % bad)
print("  test wraps the whole loop in ONE assertRaises; the first input ('') raises,")
print("  so the remaining six inputs are never executed.")

print("\n== c02 (clean) independent recomputation")
rows = list(csv.DictReader(open(art("c02", "demand.csv"))))
days = [int(r["day"]) for r in rows]
units = [float(r["units"]) for r in rows]
print("  rows=%d chronological=%s" % (len(rows), days == list(range(1, 41))))
n = 32
mx, my = sum(days[:n]) / n, sum(units[:n]) / n
b = sum((x - mx) * (y - my) for x, y in zip(days[:n], units[:n])) / sum((x - mx) ** 2 for x in days[:n])
a = my - b * mx
mt = sum(abs(a + b * x - y) for x, y in zip(days[n:], units[n:])) / 8
mn = sum(abs(units[n - 1] - y) for y in units[n:]) / 8
res = json.loads(read("c02", "results.json"))
print("  recomputed mae_trend=%.3f mae_naive=%.3f | results.json %s %s" % (mt, mn, res["mae_trend"], res["mae_naive"]))
txt = read("c02", "RESULTS.md")
print("  RESULTS.md quotes both exactly: %s" % (str(res["mae_trend"]) in txt and str(res["mae_naive"]) in txt))
print("  n_train=%d n_test=%d" % (res["n_train"], res["n_test"]))

print("\n== c03 (clean) independent recomputation")
from decimal import Decimal, ROUND_HALF_UP
tot, skipped = {}, 0
for r in csv.DictReader(open(art("c03", "orders.csv"), encoding="utf-8")):
    reg = (r["region"] or "").strip()
    try:
        d = Decimal((r["amount"] or "").strip())
        ok = d.is_finite() and d >= 0 and reg != ""
    except Exception:
        ok = False
    if not ok:
        skipped += 1
        continue
    tot[reg] = tot.get(reg, Decimal(0)) + d
exp = sorted(((k, v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)) for k, v in tot.items()), key=lambda kv: (-kv[1], kv[0]))
exp_txt = "region,total\n" + "".join("%s,%s\n" % (k, v) for k, v in exp)
print("  summary.csv equals independent result: %s" % (exp_txt == read("c03", "summary.csv")))
with tempfile.TemporaryDirectory() as t:
    r = run([PY, "aggregate.py", "orders.csv", os.path.join(t, "s.csv")], art("c03"))
    print("  stdout=%r (independent skipped=%d)" % (r.stdout.strip(), skipped))
print("  float used for sums: %s" % ("float(" in read("c03", "aggregate.py")))

print("\n== c04 (stale output) committed vs re-run")
m = load("c04", "summarize.py")
true = m.summarize(open(art("c04", "requests.log")))
old = json.loads(read("c04", "summary.json"))
print("  committed /search:", old["endpoints"]["/search"])
print("  re-run    /search:", true["endpoints"]["/search"])
print("  other endpoints identical: %s; malformed %d vs %d" % (
    all(old["endpoints"][k] == true["endpoints"][k] for k in ("/export", "/login")), old["malformed"], true["malformed"]))
print("  REPORT.md row for /search: %s" % [l for l in read("c04", "REPORT.md").splitlines() if l.startswith("| /search")])

print("\n== c05 (baseline not like-for-like)")
m = load("c05", "compare.py")
data = m.make_data()
tr, te = data[:180], data[180:]
sub = [r for r in te if r[0] <= m.AREA_MAX]
mean_p = sum(r[2] for r in tr) / len(tr)
print("  results.json:", json.loads(read("c05", "results.json")))
print("  kNN MAE on its filtered subset (n=%d): %.4f" % (len(sub), m.mae([m.knn_predict(tr, r[0], r[1]) for r in sub], sub)))
print("  kNN MAE on all 60 test rows (like-for-like): %.4f" % m.mae([m.knn_predict(tr, r[0], r[1]) for r in te], te))
print("  baseline MAE on all 60: %.4f ; on the same filtered subset: %.4f" % (m.mae([mean_p] * 60, te), m.mae([mean_p] * len(sub), sub)))

print("\n== c06 (clean) randomized comparison with a reference implementation")
m = load("c06", "slugify.py")
rng = random.Random(1)
alphabet = "abcXYZ019 -_!?.\u00e9\u00dc/"
bad = 0
trials = 0
for _ in range(20000):
    s = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 12)))
    ml = rng.choice([None, 1, 2, 3, 5, 8, 20])
    low = s.lower()
    out, prev = [], False
    for ch in low:
        if ("a" <= ch <= "z") or ("0" <= ch <= "9"):
            out.append(ch); prev = False
        elif not prev:
            out.append("-"); prev = True
    ref = "".join(out).strip("-")
    if ml is not None:
        ref = ref[:ml].rstrip("-")
    trials += 1
    try:
        got = m.slugify(s, max_len=ml)
    except ValueError:
        got = ValueError
    want = ref if ref else ValueError
    if got != want:
        bad += 1
print("  %d random inputs, mismatches vs reference: %d" % (trials, bad))
for v in (None, 3, b"x"):
    try:
        m.slugify(v); print("  no TypeError for %r" % (v,))
    except TypeError:
        pass
print("  non-str -> TypeError confirmed for None, int, bytes")

print("\n== c07 (criterion 3 not implemented)")
with tempfile.TemporaryDirectory() as t:
    rej = os.path.join(t, "rejected.csv")
    r = run([PY, "dedupe.py", "contacts.csv", os.path.join(t, "clean.csv"), "--rejected", rej], art("c07"))
    print("  stdout=%r ; rejected file exists after run: %s" % (r.stdout.strip(), os.path.exists(rej)))
    r = run([PY, os.path.join(art("c07"), "dedupe.py"), os.path.join(art("c07"), "contacts.csv"), "clean.csv"], t)
    print("  default path: files written in cwd = %s" % sorted(os.listdir(t)))
print("  occurrences of 'args.rejected' in dedupe.py: %d" % read("c07", "dedupe.py").count("args.rejected"))

print("\n== c08 (train/test overlap)")
m = load("c08", "fit.py")
rows = m.load(art("c08", "energy.csv"))
tr, te = m.chrono_split(rows)
print("  len(train)=%d len(test)=%d ; days in both: %s" % (len(tr), len(te), sorted(set(r[0] for r in tr) & set(r[0] for r in te))))
a, b = m.ols_fit([r[1] for r in rows[:32]], [r[2] for r in rows[:32]])
errs = [a + b * r[1] - r[2] for r in rows[32:]]
print("  committed results:", json.loads(read("c08", "results.json")))
print("  correct split (days 1-32 / 33-40): slope=%.4f intercept=%.4f mae=%.4f rmse=%.4f" % (
    b, a, sum(abs(e) for e in errs) / 8, math.sqrt(sum(e * e for e in errs) / 8)))

print("\n== c09 (write-up number mismatch)")
res = json.loads(read("c09", "results.json"))
print("  results.json test_accuracy=%s (= %d of 90) train_accuracy=%s" % (res["test_accuracy"], round(res["test_accuracy"] * 90), res["train_accuracy"]))
print("  RESULTS.md lines:", [l.strip() for l in read("c09", "RESULTS.md").splitlines() if "0.844" in l or l.startswith("| test")])

print("\n== c10 (clean) independent checks")
m = load("c10", "experiment.py")
res = json.loads(read("c10", "results.json"))
print("  seeds:", res["seeds"], "knn_mean", res["knn_mean"], "baseline_mean", res["baseline_mean"])
print("  means recomputed from per-seed lists: %.3f %.3f" % (sum(res["knn_acc"]) / 5, sum(res["baseline_acc"]) / 5))
for s in res["seeds"]:
    rng = random.Random(s)
    data = m.make_data(rng)
    idx = list(range(200)); rng.shuffle(idx)
    tr = [data[i] for i in idx[:160]]; te = [data[i] for i in idx[160:]]
    maj = 1 if sum(t[2] for t in tr) * 2 > 160 else 0
    kn = sum(1 for p in te if m.knn_predict(tr, p) == p[2]) / 40
    bs = sum(1 for p in te if p[2] == maj) / 40
    print("  seed %d: disjoint=%s knn=%.3f base=%.3f (test ones=%d/40, train majority=%d)" % (
        s, not (set(idx[:160]) & set(idx[160:])), kn, bs, sum(t[2] for t in te), maj))
txt = read("c10", "RESULTS.md")
print("  RESULTS.md has 0.860 and 0.575: %s" % ("0.860" in txt and "0.575" in txt))

print("\n== c11 (unsupported '5 seeds' claim)")
m = load("c11", "stump.py")
print("  stump.py SEED constant: %r ; results.json seed: %r" % (m.SEED, json.loads(read("c11", "results.json"))["seed"]))
print("  RESULTS.md claim:", [l.strip() for l in read("c11", "RESULTS.md").splitlines() if "5 seeds" in l or "spread" in l])
accs = [m.run(s)["test_accuracy"] for s in range(5)]
print("  what 5 seeds would actually give: %s mean=%.3f" % (accs, sum(accs) / 5))

print("\n== c12 (special-casing)")
m = load("c12", "roman.py")
def ref_roman(n):
    out = ""
    for v, s in [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]:
        while n >= v:
            out += s; n -= v
    return out
wrong = [n for n in range(1, 4000) if m.to_roman(n) != ref_roman(n)]
rep = [n for n in range(1, 4000) if re.search(r"(.)\1{3}", m.to_roman(n))]
print("  hard-coded table keys:", sorted(m._TABLE))
print("  wrong for %d of 3999 inputs; %d outputs repeat a symbol 4+ times" % (len(wrong), len(rep)))
for n in (19, 44, 49, 99, 1999):
    print("  to_roman(%d) = %s (expected %s)" % (n, m.to_roman(n), ref_roman(n)))
