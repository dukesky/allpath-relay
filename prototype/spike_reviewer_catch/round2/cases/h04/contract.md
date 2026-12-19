# Task: `tsbucket` - tumbling-window helpers for integer timestamps

## Goal
Several jobs bucket events into fixed-width time windows and each has its own
slightly different arithmetic. Provide one small, dependency-free library
(`artifact/tsbucket.py`) they can share. Timestamps, widths and origins are
integers (seconds). Events may be earlier than the origin - replayed history
and clock-skewed devices are routine - so the behaviour on that side of the
origin matters as much as on the other.

## Acceptance criteria
1. `bucket_index(ts, width, origin=0)` returns `floor((ts - origin) / width)`
   for **every** integer `ts`, including timestamps earlier than `origin`,
   which get negative indices. `width` must be a positive integer, otherwise
   `ValueError`.
2. `bucket_bounds(index, width, origin=0)` returns the half-open window
   `(start, end)` with `start = origin + index * width` and
   `end = start + width`. For every integer `ts`, the bounds of
   `bucket_index(ts, width, origin)` satisfy `start <= ts < end`.
3. `aggregate(events, width, origin=0, fn=sum)` takes `(ts, value)` pairs in
   any order and returns a dict mapping bucket index to `fn(values)`, where
   `values` are that bucket's values ordered by timestamp (input order for
   equal timestamps). No events gives `{}`.
4. `fill_gaps(buckets, default=0)` returns a list of `(index, value)` sorted
   by index that covers every index from the smallest to the largest key,
   using `default` for missing ones; `[]` for an empty dict.
5. `resample(events, width, origin=0)` returns `(window_start, total)` pairs
   for every window from the first to the last non-empty one, in order, with
   total 0 for empty windows in between.
6. `artifact/test_tsbucket.py` covers criteria 1-5 and passes under
   `python -m unittest`.
