"""h01 (clean): logsum.  Independent oracle + fuzz, CLI checks, dead-branch check."""
import json
import math
import os
import random
import re
import subprocess
import tempfile
from fractions import Fraction

from _common import PY, artifact, header, use

ART = use("h01")
import logsum  # noqa: E402

TS = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T([0-9]{2}):([0-9]{2}):([0-9]{2})")
NUM = re.compile(r"[0-9]+")


def oracle(lines, since=None, top=5):
    """Straight re-implementation of the contract, written independently."""
    valid, skipped = [], 0
    for raw in lines:
        if raw.strip() == "":
            continue
        f = raw.split()
        m = TS.fullmatch(f[0]) if len(f) == 5 else None
        ok = bool(m) and int(m.group(1)) <= 23 and int(m.group(2)) <= 59 and int(m.group(3)) <= 59
        ok = ok and bool(NUM.fullmatch(f[3])) and bool(NUM.fullmatch(f[4])) and 100 <= int(f[3]) <= 599
        if not ok:
            skipped += 1
            continue
        tod = int(m.group(1)) * 60 + int(m.group(2))
        if since is not None and tod < since:
            continue
        valid.append((f[2], int(f[3]), int(f[4])))
    n = len(valid)
    status = {c: 0 for c in ("1xx", "2xx", "3xx", "4xx", "5xx")}
    for _, st, _ in valid:
        status["%dxx" % (st // 100)] += 1
    lats = sorted(v[2] for v in valid)

    def nearest_rank(p):
        return lats[math.ceil(Fraction(p * n, 100)) - 1] if n else None

    counts = {}
    for path, _, _ in valid:
        counts[path] = counts.get(path, 0) + 1
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:top]
    return {"total": n, "skipped": skipped, "status": status,
            "error_rate": round(status["5xx"] / n, 4) if n else 0.0,
            "p50_ms": nearest_rank(50), "p95_ms": nearest_rank(95),
            "top": [[p, c] for p, c in ranked]}


def random_line(rng):
    kind = rng.random()
    ts = "2026-03-%02dT%02d:%02d:%02d" % (rng.randint(1, 28), rng.randint(0, 23),
                                           rng.randint(0, 59), rng.randint(0, 59))
    path = rng.choice(["/a", "/b", "/c", "/d/e", "/f", "/g", "/h"])
    status = rng.choice([100, 200, 200, 200, 204, 301, 404, 500, 503, 599])
    lat = rng.randint(0, 5000)
    if kind < 0.70:
        return "%s GET %s %d %d" % (ts, path, status, lat)
    bad = ["", "   ", "junk", ts + " GET " + path + " 200", ts + " GET " + path + " 200 5 x",
           ts.replace("T", " ") + " GET " + path + " 200 5", "2026-03-04T24:00:00 GET /a 200 5",
           "2026-03-04T10:61:00 GET /a 200 5", ts + " GET /a 99 5", ts + " GET /a 600 5",
           ts + " GET /a 200 -5", ts + " GET /a 2e2 5", ts + " GET /a +200 5", ts + " GET /a 200 1.5",
           ts + " GET /a 2_0_0 5", ts + "\tGET\t/tab\t200\t7"]
    return rng.choice(bad)


def cli(*args):
    p = subprocess.run([PY, os.path.join(ART, "logsum.py")] + list(args), capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr


header("h01: fuzz logsum.summarise against an independent oracle")
rng = random.Random(20261218)
mismatch = 0
runs = 3000
for _ in range(runs):
    lines = [random_line(rng) for _ in range(rng.randint(0, 60))]
    since = rng.choice([None, None, rng.randint(0, 1439)])
    top = rng.randint(1, 8)
    if logsum.summarise(lines, since=since, top=top) != oracle(lines, since, top):
        mismatch += 1
print("random logs compared: %d, mismatches: %d" % (runs, mismatch))

header("h01: nearest-rank percentile, all n in 1..300 for p in (50, 95)")
bad = 0
for n in range(1, 301):
    vals = list(range(1000, 1000 + n))
    for p in (50, 95):
        if logsum.pct(vals, p) != vals[math.ceil(Fraction(p * n, 100)) - 1]:
            bad += 1
print("percentile mismatches:", bad)

header("h01: CLI behaviour (criteria 1, 5)")
sample = os.path.join(ART, "sample", "access.log")
code, out, err = cli(sample, "--format", "json")
data = json.loads(out)
print("json exit:", code, "| keys sorted:", list(data) == sorted(data), "| keys:", list(data))
print("json equals oracle on sample:", data == oracle(open(sample).read().splitlines()))
code, out, err = cli(sample)
print("text exit:", code, "| first lines:", out.splitlines()[:4])
code, out, err = cli(os.path.join(ART, "missing.log"))
print("missing file -> exit %d, stdout empty: %s, stderr: %s" % (code, out == "", err.strip()[:60]))
code, out, err = cli(sample, "--top", "0")
print("--top 0 -> exit %d, stdout empty: %s" % (code, out == ""))
code, out, err = cli(sample, "--since", "25:00")
print("--since 25:00 -> exit %d" % code)
with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
    fh.write("\n\nnot a log line\n")
code, out, err = cli(fh.name, "--format", "json")
print("only junk ->", code, out.strip())
os.unlink(fh.name)

header("h01: the suspicious-looking part - dead branches are unreachable")
src = open(os.path.join(ART, "logsum.py")).read()
print("LEGACY_PCT value:", logsum.LEGACY_PCT, "| assignments to LEGACY_PCT in source:",
      len(re.findall(r"^\s*LEGACY_PCT\s*=", src, flags=re.M)))
print("DEBUG value:", logsum.DEBUG, "| references to os.environ:", src.count("environ"))
code, out, err = cli(sample, "--format", "xml")
print("--format xml -> exit %d (argparse rejects it), stdout empty: %s" % (code, out == ""))
print("old_percentile called only under LEGACY_PCT:", src.count("old_percentile(") == 2)
