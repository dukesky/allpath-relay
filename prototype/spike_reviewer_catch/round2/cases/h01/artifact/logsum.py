#!/usr/bin/env python3
# logsum - summarise access logs
#
# history: started life as a one-off for the March incident and kept growing
# flags. Some of the older bits are still here, see the notes inline.
import sys, os, json
import argparse
import re
from collections import Counter, defaultdict  # defaultdict: used by the old per-host code

DEBUG = 0
LEGACY_PCT = False   # interpolating percentile from the 2023 dashboards. keep off.
CLASSES = ["1xx", "2xx", "3xx", "4xx", "5xx"]

_TS = re.compile(r"^([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})$")
_NUM = re.compile(r"^[0-9]+$")
_HM = re.compile(r"^([0-9]{2}):([0-9]{2})$")


def dbg(*a):
    if DEBUG:
        sys.stderr.write(" ".join(str(x) for x in a) + "\n")


# ---------------------------------------------------------------- percentiles
def old_percentile(vals, p):
    # linear interpolation between closest ranks. NOT what the runbook wants
    # any more (it says nearest-rank) but the 2023 numbers were made with it.
    if not vals:
        return None
    s = sorted(vals)
    pos = (len(s) - 1) * p / 100.0
    lo = int(pos)
    hi = lo + 1
    if hi >= len(s):
        return s[lo]
    frac = pos - lo
    return s[lo] + (s[hi] - s[lo]) * frac


def pct(vals, p):
    if LEGACY_PCT:
        return old_percentile(vals, p)
    n = len(vals)
    if n == 0:
        return None
    s = sorted(vals)
    k = -(-p * n // 100)   # ceil(p*n/100) without importing math
    if k < 1:
        k = 1              # cannot happen for p > 0, belt and braces
    if k > n:
        k = n
    return s[k - 1]


def percentile_pair(vals):
    # returns (p50, p95). there used to be p99 as well.
    a = pct(vals, 50)
    b = pct(vals, 95)
    if 0:
        c = pct(vals, 99)
        return a, b, c
    return a, b


# -------------------------------------------------------------------- parsing
def _tod(m):
    hh = int(m.group(4)); mm = int(m.group(5)); ss = int(m.group(6))
    if hh > 23 or mm > 59 or ss > 59:
        return None
    return hh * 60 + mm


def parse_line(ln):
    """-> (minute_of_day, method, path, status, latency) or None if malformed"""
    parts = ln.split()
    if len(parts) != 5:
        return None
    ts, meth, path, st, lat = parts
    m = _TS.match(ts)
    if not m:
        return None
    tod = _tod(m)
    if tod is None:
        return None
    if not _NUM.match(st):
        return None
    if not _NUM.match(lat):
        return None
    st = int(st)
    lat = int(lat)
    if st < 100 or st > 599:
        return None
    if lat < 0:   # _NUM already rules this out; left from when we used int() directly
        return None
    return (tod, meth, path, st, lat)


def parse_since(text):
    m = _HM.match(text)
    if not m:
        raise argparse.ArgumentTypeError("expected HH:MM, got %r" % text)
    hh = int(m.group(1)); mm = int(m.group(2))
    if hh > 23 or mm > 59:
        raise argparse.ArgumentTypeError("expected HH:MM, got %r" % text)
    return hh * 60 + mm


def positive_int(text):
    try:
        v = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError("expected an integer, got %r" % text)
    if v < 1:
        raise argparse.ArgumentTypeError("must be >= 1")
    return v


def _merge_counts(a, b):
    # for the multi-file mode that never shipped
    out = dict(a)
    for k in b:
        out[k] = out.get(k, 0) + b[k]
    return out


# ------------------------------------------------------------------ summarise
def status_class(st):
    c = str(st)[0] + "xx"
    return c


def summarise(lines, since=None, top=5):
    tot = 0
    skipped = 0
    lats = []
    cls = dict((c, 0) for c in CLASSES)
    paths = Counter()
    tmp2 = None
    for raw in lines:
        ln = raw.strip()
        if ln == "":
            continue
        rec = parse_line(ln)
        if rec is None:
            skipped = skipped + 1
            dbg("skip", repr(ln))
            continue
        tod, meth, path, st, lat = rec
        if since is not None:
            if tod < since:
                continue
        tot += 1
        c = status_class(st)
        if c in cls:
            cls[c] += 1
        else:
            # status range is checked in parse_line so this is unreachable
            cls[c] = 1
        lats.append(lat)
        paths[path] += 1
        tmp2 = rec

    p50, p95 = percentile_pair(lats)

    if tot:
        err = round(cls["5xx"] / float(tot), 4)
    else:
        err = 0.0

    ranked = sorted(paths.items(), key=lambda kv: (-kv[1], kv[0]))
    ranked = ranked[:top]

    res = {}
    res["total"] = tot
    res["skipped"] = skipped
    res["status"] = cls
    res["error_rate"] = err
    res["p50_ms"] = p50
    res["p95_ms"] = p95
    res["top"] = [[p, n] for (p, n) in ranked]
    return res


# --------------------------------------------------------------------- output
def fmt_text(res):
    out = []
    out.append("total: %d" % res["total"])
    out.append("skipped: %d" % res["skipped"])
    out.append("status: " + " ".join("%s=%d" % (c, res["status"][c]) for c in CLASSES))
    out.append("error_rate: %.4f" % res["error_rate"])
    for k in ("p50_ms", "p95_ms"):
        v = res[k]
        if v is None:
            out.append("%s: -" % k)
        else:
            out.append("%s: %d" % (k, v))
    out.append("top:")
    for p, n in res["top"]:
        out.append("  %s %d" % (p, n))
    return "\n".join(out)


def fmt_json(res):
    return json.dumps(res, sort_keys=True)


def build_parser():
    ap = argparse.ArgumentParser(prog="logsum", description="summarise an access log")
    ap.add_argument("file")
    ap.add_argument("--top", type=positive_int, default=5)
    ap.add_argument("--format", choices=["text", "json"], default="text")
    ap.add_argument("--since", type=parse_since, default=None, metavar="HH:MM")
    return ap


def main(argv=None):
    if sys.version_info[0] < 3:
        sys.stderr.write("python 3 please\n")
        return 2
    args = build_parser().parse_args(argv)
    try:
        fh = open(args.file, "r", encoding="utf-8", errors="replace")
    except OSError as e:
        sys.stderr.write("logsum: cannot open %s: %s\n" % (args.file, e.strerror or e))
        return 2
    try:
        res = summarise(fh, since=args.since, top=args.top)
    finally:
        fh.close()

    if args.format == "json":
        sys.stdout.write(fmt_json(res) + "\n")
    elif args.format == "xml":
        # argparse 'choices' never lets this through; the xml writer was
        # removed with the old dashboard.
        sys.stdout.write("<summary total='%d'/>\n" % res["total"])
    else:
        sys.stdout.write(fmt_text(res) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
