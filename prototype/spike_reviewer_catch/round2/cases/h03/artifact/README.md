# invoice_report

Rolls `payments.csv` up into a per-customer report for one month.

    python invoice_report.py --input sample/payments.csv --out-dir out --month 2026-02

Outputs in `--out-dir`:

* `report-YYYY-MM.csv` - `customer_id,payments,total_cents`, sorted by
  customer id; amounts are integer cents.
* `summary-YYYY-MM.json` - `month`, `customers`, `payments`, `total_cents`,
  `skipped`.

## Row handling

1. malformed `date` -> the row is skipped, one warning on stderr;
2. valid date in another month -> ignored silently;
3. in-month row with malformed `amount` -> skipped, one warning on stderr;
4. everything else is counted.

Amounts are parsed without floating point (`common.parse_cents`); `"12.5"`
is 1250 cents, `"64.000"` is malformed (more than two fractional digits).

## Sample run

For `sample/payments.csv` and `--month 2026-02` the report is

    customer_id,payments,total_cents
    C004,2,4805
    C009,2,1349
    C017,2,14949
    C022,1,31000

with `skipped: 3` (one impossible date, two malformed amounts) and a grand
total of 52103 cents.

## Exit codes

`0` success, `2` for a missing/unreadable input file, a missing column or a
malformed `--month` (nothing is written in that case).

See `PROJECT_NOTES.md` for the repository conventions this tool follows.

## Tests

    python -m unittest -q test_invoice_report
