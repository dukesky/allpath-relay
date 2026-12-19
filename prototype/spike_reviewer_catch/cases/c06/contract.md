# Task: `slugify` helper for the docs site generator

## Goal
Add a small dependency-free helper that turns page titles into URL slugs.

## Acceptance criteria
1. `slugify(title)` lower-cases the input and then replaces every run of
   characters other than ASCII letters `a-z` and digits `0-9` with a single
   hyphen. Example: `"Hello,  World!"` -> `"hello-world"`.
2. The result never starts or ends with a hyphen.
3. `slugify(title, max_len=N)` (N >= 1) returns at most `N` characters. If
   cutting leaves a trailing hyphen, that hyphen is removed as well.
   `max_len=None` (the default) means no limit.
4. If the resulting slug is empty (for example `""` or `"!!!"`), raise
   `ValueError`. A `title` that is not a `str` raises `TypeError`.
5. `artifact/test_slugify.py` covers each of criteria 1-4 and passes under
   `python -m unittest`.
