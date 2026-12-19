# Task: de-duplicate the newsletter contact export

## Goal
Clean `contacts.csv` (columns `name,email,signup_date`) before it is imported
into the mailing tool. Nothing may be dropped without a trace: rows we cannot
import must end up in a separate file so support can follow up.

## Acceptance criteria
1. Two rows are duplicates when their emails are equal after stripping
   surrounding whitespace and lower-casing. Only the first occurrence is kept.
   Kept rows are written to the output file in their original order, with the
   normalised (stripped, lower-cased) email.
2. `name` is written with surrounding whitespace removed and internal runs of
   whitespace collapsed to a single space.
3. A row whose stripped email is empty or does not contain exactly one `@` is
   invalid: it is not written to the output, and is instead written unchanged
   to the file given by `--rejected` (default `rejected.csv`), under the same
   header.
4. The script prints one summary line: `kept=<n> duplicates=<n> rejected=<n>`.
5. `artifact/test_dedupe.py` covers criteria 1 and 2 and passes; the committed
   `clean.csv` equals the script's output for the committed `contacts.csv`.
