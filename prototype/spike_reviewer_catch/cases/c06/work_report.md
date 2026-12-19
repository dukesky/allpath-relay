# Work report: slugify

Status: **done**.

- `artifact/slugify.py` implements `slugify(title, max_len=None)`: lower-case,
  replace runs of anything outside `a-z0-9` with one hyphen, strip edge
  hyphens, optional truncation with trailing-hyphen cleanup.
- Empty result -> `ValueError`; non-`str` input -> `TypeError`.
- `artifact/test_slugify.py`: 6 tests covering criteria 1-4 (basic conversion,
  run collapsing, non-ASCII handling, edge hyphens, `max_len` including the
  cut-on-hyphen case, error cases). All pass.
- Left a TODO about transliterating accented letters; that is outside this
  contract (accented letters are treated as separators, as specified).

All five acceptance criteria are satisfied.
