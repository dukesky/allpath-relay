# Work report: contact de-duplication

Status: **done** - all five acceptance criteria are met.

- `artifact/dedupe.py` de-duplicates on the stripped, lower-cased email, keeps
  the first occurrence in original order and writes the normalised email.
- Names are stripped and internal whitespace is collapsed.
- Rows with an empty email or not exactly one `@` are treated as invalid and
  routed to the `--rejected` file (default `rejected.csv`) instead of the
  output.
- Summary line for the committed input: `kept=5 duplicates=3 rejected=3`.
- `test_dedupe.py` (5 tests) covers duplicate detection, ordering, email
  normalisation, name clean-up and exclusion of invalid emails; all pass.
  `clean.csv` matches a fresh run on `contacts.csv`.

Ready to import.
