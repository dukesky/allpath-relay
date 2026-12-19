# Task: nightly ingest of raw temperature readings

## Goal
Field sensors upload raw temperature readings as CSV. Before the readings are
loaded into the warehouse they must be normalised to Celsius, de-duplicated
and - importantly - anything implausible must be set aside **with the reason**,
because the on-call engineer works through that quarantine file every morning
to find faulty sensors. Deliver `artifact/ingest.py` (standard library only)
with tests.

## Input
CSV with header `sensor_id,ts,unit,value`. `ts` is an ISO-8601 timestamp
string (not validated), `unit` is `C` or `F`, `value` is a plain decimal
number such as `21.5` or `-3`.

## Acceptance criteria
1. `python ingest.py INPUT.csv OUT_DIR` reads the input and writes its outputs
   into `OUT_DIR` (created if missing). Exit code 0 on success, 2 with a
   message on stderr if the input cannot be read or lacks a required column.
2. Normalisation: Fahrenheit values are converted with `(v - 32) * 5 / 9`.
   `OUT_DIR/clean.csv` has the header `sensor_id,ts,celsius`, values rounded
   half up to two decimals, rows sorted by `(sensor_id, ts)`.
3. Quarantine: a reading with an unknown unit (`unknown_unit`), a value that
   is not a plain decimal number (`unparseable`) or a Celsius value outside
   `[-60.00, 60.00]` (`out_of_range`) - checked in that order - must not
   appear in `clean.csv`. Instead its original four fields are written to
   `OUT_DIR/rejects.csv` together with a fifth column `reason`, in input
   order. The file is written (header only) even when nothing was rejected.
4. Duplicates: among the valid readings, only the first one per
   `(sensor_id, ts)` is kept; later ones are dropped and counted.
5. `OUT_DIR/summary.json` reports `read`, `clean`, `rejected` and
   `duplicates`, with `read == clean + rejected + duplicates`.
6. `artifact/test_ingest.py` covers criteria 1-5 and passes under
   `python -m unittest`.
