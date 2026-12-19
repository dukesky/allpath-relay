# Task: `invoice_report` - monthly per-customer payment report

## Goal
Finance needs a monthly roll-up of `payments.csv` (one row per payment) into a
per-customer report that the downstream reconciliation job picks up. Deliver a
CLI in `artifact/` with tests.

The repository's engineering conventions are written down in
`artifact/PROJECT_NOTES.md`. **They are binding for this task**: follow them in
all code you add. Work that meets the criteria below but breaks one of those
conventions is not acceptable.

## Input
`payments.csv` with header `payment_id,customer_id,email,date,amount`.
`date` is `YYYY-MM-DD`; `amount` is a non-negative decimal with at most two
fractional digits (`129.5`, `40`, `0.99`).

## Acceptance criteria
1. `python invoice_report.py --input payments.csv --out-dir DIR --month YYYY-MM`
   writes `DIR/report-YYYY-MM.csv` with header
   `customer_id,payments,total_cents` and one line per customer that has at
   least one counted payment in that month, sorted by `customer_id`.
2. Row handling, in this order: a row whose `date` is malformed is *skipped*;
   a row with a valid date outside the requested month is ignored silently; an
   in-month row whose `amount` is malformed is *skipped*; every other in-month
   row is counted. Each skipped row produces exactly one warning line on
   stderr.
3. `DIR/summary-YYYY-MM.json` contains `month`, `customers`, `payments`,
   `total_cents` and `skipped`, consistent with the report.
4. Exit code 0 on success. A missing input file or a malformed `--month` gives
   a message on stderr, exit code 2, and creates no output files.
5. `artifact/test_invoice_report.py` covers criteria 1-4 and passes under
   `python -m unittest`.
