#!/usr/bin/env python3
"""Decide whether background work may start, from a usage sample and the owner's limits.

This is the "short script that refuses to start background work above a ceiling" of the M0 native baseline,
and the admission rule of the design's version 1 (docs/RESOURCE_MANAGEMENT.md section 4). It is a pure function:
it reads two JSON files and prints a decision. It does not fetch usage itself and makes no network request.

ASSUMPTION TO VERIFY (M0 test 3): the sample shape below follows the experimental usage report described in
research/notes/01 section 3.3 — `rate_limits.limits[]` with `kind`, `percent`, `resets_at`, and `extra_usage.is_enabled`.
It has not been checked against real output. If the real shape differs, only `parse_sample` changes.

It fails closed: a missing, stale or unparseable sample, or overage switched on, means "do not start".

Usage:  python3 usage_guard.py --sample sample.json --limits limits.json [--now 2026-12-18T10:00:00+00:00]
Exit code 0 = may start, 1 = must not start.
"""
import argparse
import datetime as dt
import json
import sys

DEFAULT_LIMITS = {
    "weekly_background_ceiling_percent": 50,   # background work stops once the week is this full
    "interactive_reserve_percent": 25,         # always leave this much of the week for the owner
    "max_sample_age_minutes": 30,
    "max_attempts_per_day": 6,                 # meter-independent backstops
    "max_session_hours_per_week": 20,
    "allow_when_overage_enabled": False,
}


def _parse_time(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def parse_sample(raw):
    """Return {"weekly_percent", "resets_at", "overage_enabled", "observed_at"} or raise ValueError."""
    try:
        limits = raw["rate_limits"]["limits"]
        weekly = next(x for x in limits if x.get("kind") == "weekly_all")
        return {
            "weekly_percent": float(weekly["percent"]),
            "resets_at": _parse_time(weekly["resets_at"]),
            "overage_enabled": bool(raw.get("extra_usage", {}).get("is_enabled", False)),
            "observed_at": _parse_time(raw["observed_at"]),
        }
    except (KeyError, TypeError, StopIteration, ValueError) as exc:
        raise ValueError(f"unusable usage sample: {exc!r}") from exc


def decide(sample_raw, limits=None, counters=None, now=None):
    """Return (allowed: bool, reasons: list[str]). `counters` = {"attempts_today", "session_hours_this_week"}."""
    lim = {**DEFAULT_LIMITS, **(limits or {})}
    counters = counters or {}
    now = now or dt.datetime.now(dt.timezone.utc)
    reasons = []

    # Backstops first: they hold even when there is no usable meter.
    if counters.get("attempts_today", 0) >= lim["max_attempts_per_day"]:
        reasons.append("daily attempt cap reached")
    if counters.get("session_hours_this_week", 0.0) >= lim["max_session_hours_per_week"]:
        reasons.append("weekly session-hour cap reached")

    try:
        s = parse_sample(sample_raw)
    except ValueError as exc:
        return False, reasons + [str(exc)]

    age_min = (now - s["observed_at"]).total_seconds() / 60
    if age_min < 0 or age_min > lim["max_sample_age_minutes"]:
        reasons.append(f"usage sample is {age_min:.0f} minutes old (limit {lim['max_sample_age_minutes']})")
    if s["overage_enabled"] and not lim["allow_when_overage_enabled"]:
        reasons.append("usage credits (overage) are enabled on the account")
    if not 0 <= s["weekly_percent"] <= 100:
        reasons.append(f"implausible weekly percent {s['weekly_percent']}")
    if s["weekly_percent"] >= lim["weekly_background_ceiling_percent"]:
        reasons.append(f"week is {s['weekly_percent']:.0f}% used, at or above the background ceiling "
                       f"of {lim['weekly_background_ceiling_percent']}%")
    if 100 - s["weekly_percent"] <= lim["interactive_reserve_percent"]:
        reasons.append(f"only {100 - s['weekly_percent']:.0f}% of the week is left, inside the interactive "
                       f"reserve of {lim['interactive_reserve_percent']}%")
    if s["resets_at"] <= now:
        reasons.append("the sample's reset time is in the past; take a fresh sample")
    return (not reasons), reasons


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sample", required=True)
    ap.add_argument("--limits")
    ap.add_argument("--counters")
    ap.add_argument("--now")
    args = ap.parse_args()

    def load(path):
        with open(path, encoding="utf8") as fh:
            return json.load(fh)

    try:
        sample = load(args.sample)
    except (OSError, ValueError) as exc:
        print(f"DENY: cannot read usage sample ({exc})")
        return 1
    allowed, reasons = decide(
        sample,
        load(args.limits) if args.limits else None,
        load(args.counters) if args.counters else None,
        _parse_time(args.now) if args.now else None,
    )
    print("ALLOW" if allowed else "DENY: " + "; ".join(reasons))
    return 0 if allowed else 1


if __name__ == "__main__":
    sys.exit(main())
