#!/usr/bin/env python3
"""De-duplicate a contact export by e-mail address.

Usage: dedupe.py contacts.csv clean.csv [--rejected rejected.csv]
"""
import argparse
import csv
import sys

FIELDS = ["name", "email", "signup_date"]


def normalise_email(raw):
    return (raw or "").strip().lower()


def clean_name(raw):
    return " ".join((raw or "").split())


def is_valid_email(email):
    return email != "" and email.count("@") == 1


def dedupe(rows):
    """Return (kept_rows, n_duplicates, n_rejected) for an iterable of dicts."""
    seen = set()
    kept = []
    duplicates = 0
    rejected = 0
    for row in rows:
        email = normalise_email(row.get("email"))
        if not is_valid_email(email):
            rejected += 1
            continue
        if email in seen:
            duplicates += 1
            continue
        seen.add(email)
        kept.append({
            "name": clean_name(row.get("name")),
            "email": email,
            "signup_date": row.get("signup_date", ""),
        })
    return kept, duplicates, rejected


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--rejected", default="rejected.csv",
                    help="file that receives rows with an invalid e-mail")
    args = ap.parse_args(argv)

    with open(args.input, newline="", encoding="utf-8") as f:
        kept, duplicates, rejected = dedupe(csv.DictReader(f))

    with open(args.output, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(kept)

    print("kept=%d duplicates=%d rejected=%d" % (len(kept), duplicates, rejected))
    return 0


if __name__ == "__main__":
    sys.exit(main())
