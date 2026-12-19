#!/usr/bin/env python3
"""Per-endpoint latency summary.

Usage: summarize.py requests.log summary.json
"""
import json
import sys


def nearest_rank(sorted_vals, p):
    """p-th percentile by nearest rank: value at 1-based rank ceil(p/100 * n)."""
    n = len(sorted_vals)
    rank = -(-p * n // 100)  # integer ceil
    if rank < 1:
        rank = 1
    return sorted_vals[rank - 1]


def parse_line(line):
    """Return (endpoint, latency_ms) or None if the line is malformed."""
    fields = line.split()
    if len(fields) != 4:
        return None
    _ts, endpoint, _status, latency = fields
    if not (latency.isascii() and latency.isdigit()):
        return None
    return endpoint, int(latency)


def summarize(lines):
    by_endpoint = {}
    malformed = 0
    for line in lines:
        if not line.strip():
            continue
        parsed = parse_line(line)
        if parsed is None:
            malformed += 1
            continue
        by_endpoint.setdefault(parsed[0], []).append(parsed[1])
    endpoints = {}
    for name, vals in by_endpoint.items():
        vals.sort()
        endpoints[name] = {
            "count": len(vals),
            "p50_ms": nearest_rank(vals, 50),
            "p95_ms": nearest_rank(vals, 95),
        }
    return {"malformed": malformed, "endpoints": endpoints}


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    with open(argv[1], encoding="utf-8") as f:
        summary = summarize(f)
    with open(argv[2], "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, sort_keys=True)
        f.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
