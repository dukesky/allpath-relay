#!/usr/bin/env python3
"""Monthly per-customer payment report.

    python invoice_report.py --input payments.csv --out-dir out --month 2026-02
"""
import argparse
import csv
import io
import json
import os
import sys

import common

TOOL = "invoice-report"
REPORT_HEADER = ["customer_id", "payments", "total_cents"]
REQUIRED_COLUMNS = ("payment_id", "customer_id", "email", "date", "amount")


class InputError(Exception):
    """Problems with the arguments or the input file (exit code 2)."""


def build_parser():
    ap = argparse.ArgumentParser(prog=TOOL, description=__doc__.splitlines()[0])
    ap.add_argument("--input", required=True, help="payments.csv")
    ap.add_argument("--out-dir", required=True, help="directory for the outputs")
    ap.add_argument("--month", required=True, help="YYYY-MM")
    return ap


def read_rows(path):
    """Yield ``(line_number, row_dict)`` for every data row of the CSV."""
    try:
        fh = open(path, "r", encoding="utf-8", newline="")
    except OSError as exc:
        raise InputError("cannot read %s: %s" % (path, exc.strerror or exc))
    with fh:
        reader = csv.DictReader(fh)
        missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise InputError("%s: missing column(s): %s" % (path, ", ".join(missing)))
        for row in reader:
            yield reader.line_num, row


def collect(rows, month):
    """Aggregate counted payments per customer.

    Returns ``(per_customer, skipped)`` where ``per_customer`` maps
    customer_id -> [payment_count, total_cents].
    """
    per_customer = {}
    skipped = 0
    for lineno, row in rows:
        try:
            year, mon, _day = common.parse_date(row.get("date") or "")
        except ValueError as exc:
            skipped += 1
            common.warn(TOOL, "skipping %s: %s" % (common.row_label(lineno, row), exc))
            continue
        if (year, mon) != month:
            continue
        try:
            cents = common.parse_cents(row.get("amount") or "")
        except ValueError as exc:
            skipped += 1
            common.warn(TOOL, "skipping %s: %s" % (common.row_label(lineno, row), exc))
            continue
        entry = per_customer.setdefault((row.get("customer_id") or "").strip(), [0, 0])
        entry[0] += 1
        entry[1] += cents
    return per_customer, skipped


def render_report(per_customer):
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(REPORT_HEADER)
    for customer_id in sorted(per_customer):
        count, cents = per_customer[customer_id]
        writer.writerow([customer_id, count, cents])
    return buf.getvalue()


def build_summary(month_text, per_customer, skipped):
    return {
        "month": month_text,
        "customers": len(per_customer),
        "payments": sum(v[0] for v in per_customer.values()),
        "total_cents": sum(v[1] for v in per_customer.values()),
        "skipped": skipped,
    }


def write_report(path, per_customer):
    common.atomic_write_text(path, render_report(per_customer))


def write_summary(path, summary):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2, sort_keys=True)
        fh.write("\n")


def run(input_path, out_dir, month_text):
    try:
        month = common.parse_month(month_text)
    except ValueError:
        raise InputError("--month must look like YYYY-MM, got %r" % (month_text,))
    # Read everything before creating any output so that input problems leave
    # the output directory untouched.
    per_customer, skipped = collect(read_rows(input_path), month)

    os.makedirs(out_dir, exist_ok=True)
    label = "%04d-%02d" % month
    report_path = os.path.join(out_dir, "report-%s.csv" % label)
    summary_path = os.path.join(out_dir, "summary-%s.json" % label)
    summary = build_summary(label, per_customer, skipped)
    write_report(report_path, per_customer)
    write_summary(summary_path, summary)
    return summary


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        summary = run(args.input, args.out_dir, args.month)
    except InputError as exc:
        common.fail(TOOL, str(exc))
        return 2
    sys.stderr.write("%s: %d payment(s) from %d customer(s), total %s, %d skipped\n" % (
        TOOL, summary["payments"], summary["customers"],
        common.format_cents(summary["total_cents"]), summary["skipped"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
