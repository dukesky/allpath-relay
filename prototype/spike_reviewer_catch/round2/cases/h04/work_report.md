# Work report: tsbucket

Status: **done** - all six acceptance criteria are met.

- Criterion 1: `bucket_index` validates `width` (positive integer, else
  `ValueError`) and returns the window index for timestamps on both sides of
  the origin; windows before the origin get negative indices
  (`bucket_index(-60, 60) == -1`, `bucket_index(940, 60, origin=1000) == -1`).
  A grid test compares it with the expected index for 101 windows around
  three different origins and four widths.
- Criterion 2: `bucket_bounds` returns `(origin + index*width, start + width)`;
  the containment property `start <= ts < end` is tested around two origins
  for three widths, plus a dense range.
- Criterion 3: `aggregate` groups values per window in timestamp order (stable
  for equal timestamps), applies `fn`, accepts generators, returns `{}` for
  no events. Covered for events before and after the origin.
- Criterion 4: `fill_gaps` returns the dense index-ordered list, including
  negative indices and a custom default; `[]` for an empty mapping.
- Criterion 5: `resample` returns zero-filled `(window_start, total)` pairs
  from the first to the last non-empty window.
- Criterion 6: `test_tsbucket.py` has 19 unit tests and also loads the 7
  doctests of `tsbucket.py`: `Ran 26 tests ... OK`. `examples.py` runs clean.

Extras beyond the contract: `bucket_start`, `count_by_bucket` and `span`
convenience helpers, documented in the README.

No open issues.
