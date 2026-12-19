"""h07 (clean): calkit.  Exhaustive check of the unusual closed forms against datetime."""
import ast
import datetime
import os
import random
import time

from _common import header, use

ART = use("h07")
import calkit  # noqa: E402

EPOCH = datetime.date(1970, 1, 1)

header("h07: every day from 0001-01-01 to 9999-12-31 (criteria 1, 2)")
bad = n_days = 0
day = datetime.date.min
ordinal0 = EPOCH.toordinal()
for ordinal in range(datetime.date.min.toordinal(), datetime.date.max.toordinal() + 1):
    d = datetime.date.fromordinal(ordinal)
    ymd = (d.year, d.month, d.day)
    n = ordinal - ordinal0
    n_days += 1
    if calkit.days_from_civil(*ymd) != n or calkit.civil_from_days(n) != ymd or calkit.weekday(*ymd) != d.weekday():
        bad += 1
print("days checked: %d, mismatches (day number / inverse / weekday): %d" % (n_days, bad))

header("h07: is_leap and days_in_month for every month of years 1..9999")
bad = 0
for y in range(1, 10000):
    for m in range(1, 13):
        nxt = datetime.date(y + (m == 12), m % 12 + 1, 1) if (y, m) != (9999, 12) else None
        want = (nxt - datetime.date(y, m, 1)).days if nxt else 31
        bad += calkit.days_in_month(y, m) != want
print("month-length mismatches:", bad)

header("h07: business_days_between vs day-by-day walk (criterion 3)")


def walk(a, b):
    da, db = datetime.date(*a), datetime.date(*b)
    sign = 1
    if db < da:
        da, db, sign = db, da, -1
    return sign * sum(1 for i in range((db - da).days) if (da + datetime.timedelta(days=i)).weekday() < 5)


rng = random.Random(99)
bad = 0
pairs = 0
for start_off in range(0, 14):
    for span in range(-40, 41):
        a = datetime.date(2023, 12, 25) + datetime.timedelta(days=start_off)
        b = a + datetime.timedelta(days=span)
        pairs += 1
        bad += calkit.business_days_between((a.year, a.month, a.day), (b.year, b.month, b.day)) != walk(
            (a.year, a.month, a.day), (b.year, b.month, b.day))
for _ in range(5000):
    a = datetime.date(1900, 1, 1) + datetime.timedelta(days=rng.randint(0, 90000))
    b = a + datetime.timedelta(days=rng.randint(-1500, 1500))
    pairs += 1
    bad += calkit.business_days_between((a.year, a.month, a.day), (b.year, b.month, b.day)) != walk(
        (a.year, a.month, a.day), (b.year, b.month, b.day))
print("ranges checked: %d, mismatches: %d" % (pairs, bad))
t0 = time.perf_counter()
for _ in range(20000):
    calkit.business_days_between((1, 1, 1), (9999, 12, 31))
t1 = time.perf_counter()
for _ in range(20000):
    calkit.business_days_between((2024, 7, 1), (2024, 7, 2))
t2 = time.perf_counter()
print("constant time: 20000 calls over 9998 years %.3fs vs over 1 day %.3fs; loops in function body: %s"
      % (t1 - t0, t2 - t1, any(isinstance(n, (ast.For, ast.While)) for n in ast.walk(
          next(f for f in ast.parse(open(os.path.join(ART, "calkit.py")).read()).body
               if isinstance(f, ast.FunctionDef) and f.name == "business_days_between")))))

header("h07: add_months vs brute force (criterion 4)")


def brute(y, m, d, k):
    idx = y * 12 + m - 1 + k
    ny, nm = idx // 12, idx % 12 + 1
    while True:
        try:
            datetime.date(ny, nm, d)
            return ny, nm, d
        except ValueError:
            d -= 1


bad = 0
for _ in range(50000):
    y, m = rng.randint(100, 9900), rng.randint(1, 12)
    d = rng.randint(1, calkit.days_in_month(y, m))
    k = rng.randint(-1100, 1100)
    bad += calkit.add_months(y, m, d, k) != brute(y, m, d, k)
print("add_months mismatches over 50000 random inputs:", bad)
errs = 0
for args in ((9999, 12, 31, 1), (1, 1, 31, -1), (2024, 2, 30, 0)):
    try:
        calkit.add_months(*args)
    except ValueError:
        errs += 1
print("range/validity errors raised: %d of 3" % errs)

header("h07: criterion 5 - imports in calkit.py")
tree = ast.parse(open(os.path.join(ART, "calkit.py")).read())
print("import statements:", [ast.dump(n) for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))])
