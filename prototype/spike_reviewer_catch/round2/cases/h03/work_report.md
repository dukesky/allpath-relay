# Work report: invoice_report

Status: **done** - all five acceptance criteria are met and the conventions in
`PROJECT_NOTES.md` are followed.

- Criterion 1: `invoice_report.py --input ... --out-dir ... --month YYYY-MM`
  writes `report-YYYY-MM.csv` (`customer_id,payments,total_cents`, sorted by
  customer id, only customers with at least one counted payment).
- Criterion 2: rows are handled in the required order (malformed date ->
  skipped; other month -> ignored silently; malformed amount -> skipped;
  otherwise counted). Each skipped row gives exactly one warning on stderr
  (tested: three skipped rows in the sample, three warning lines).
- Criterion 3: `summary-YYYY-MM.json` holds `month`, `customers`, `payments`,
  `total_cents`, `skipped`, derived from the same aggregation as the report.
- Criterion 4: exit 0 on success; a missing input, a missing column or a
  malformed `--month` exits with 2 before the output directory is created.
- Criterion 5: `test_invoice_report.py` has 13 tests (4 helper tests, 9
  end-to-end tests through `main()`); all pass.

Conventions from `PROJECT_NOTES.md`:

- standard library only, `argparse`, shared helpers in `common.py`;
- money is integer cents throughout, parsed with string arithmetic
  (`common.parse_cents`), no float anywhere;
- personal data: the report and summary identify customers by `customer_id`
  only (a test asserts that no output file contains an e-mail address);
- outputs are written through `common.atomic_write_text` and are
  deterministic (sorted rows, sorted JSON keys, no timestamps);
- diagnostics go to stderr with the tool prefix, stdout stays empty, exit
  codes follow the 0 / 2 scheme.

Sample run (`--month 2026-02`): 7 payments from 4 customers, 52103 cents,
3 rows skipped.
