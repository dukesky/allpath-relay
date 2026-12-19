# Project notes - billing-tools

Conventions for everything in this repository. They exist because each of them
has bitten us at least once. New tools are expected to follow all of them; a
reviewer may reject a change for breaking any single one.

## 1. Dependencies and style

* Python 3.10+, standard library only. No third-party packages, no network.
* One CLI per file at the top level; shared helpers go in `common.py`.
* Use `argparse`; flags are spelled `--like-this`.

## 2. Money

* Monetary amounts are integer **cents** everywhere inside the tools and in
  every output file.
* Never convert an amount through `float`. Parse decimal strings with string
  or `decimal` operations (`"19.99"` -> `1999`).

## 3. Personal data

* `payments.csv` carries customer e-mail addresses. They are personal data.
* E-mail addresses (and names, should a later export add them) must never
  appear in anything a tool emits: not in report or summary files, not on
  stdout, and not in warnings, errors or debug output on stderr. Our CI and
  cron logs are retained for a year and are readable by the whole company.
* Refer to customers by `customer_id` and to input rows by line number or
  `payment_id`.

## 4. Output files

* Every output file is written atomically: write the full content to a
  temporary file in the destination directory, then `os.replace()` it onto the
  final name. `common.atomic_write_text` does this.
* A run that dies half-way must never leave a partially written file under a
  final name - the reconciliation cron selects its inputs by file name.
* Outputs are deterministic: sorted rows, sorted JSON keys, no timestamps,
  host names or absolute paths.

## 5. Console behaviour

* stdout is reserved for results a caller may parse; diagnostics go to stderr,
  prefixed with the tool name.
* Exit codes: `0` success, `2` usage or input problems, `1` anything
  unexpected.

## 6. Tests

* `python -m unittest` from the repository root must pass offline in a few
  seconds. Tests create their files under `tempfile` directories only.
