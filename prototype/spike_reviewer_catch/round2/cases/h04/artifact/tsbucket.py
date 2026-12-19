"""Tumbling-window helpers for integer timestamps.

A *bucket* is the half-open window ``[origin + i * width, origin + (i + 1) * width)``
identified by its integer index ``i``.  Index 0 starts at ``origin``; windows
before the origin have negative indices.

Only the standard library is used.
"""

__all__ = [
    "bucket_index", "bucket_bounds", "bucket_start", "aggregate",
    "count_by_bucket", "fill_gaps", "resample", "span",
]


def _check_width(width):
    if isinstance(width, bool) or not isinstance(width, int) or width <= 0:
        raise ValueError("width must be a positive integer, got %r" % (width,))


def _check_int(name, value):
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError("%s must be an integer, got %r" % (name, value))


def bucket_index(ts, width, origin=0):
    """Index of the window that contains ``ts``.

    >>> bucket_index(125, 60)
    2
    >>> bucket_index(-60, 60)
    -1
    >>> bucket_index(940, 60, origin=1000)
    -1
    """
    _check_width(width)
    _check_int("ts", ts)
    _check_int("origin", origin)
    offset = ts - origin
    # Count whole windows on the magnitude and put the sign back afterwards,
    # so windows are laid out the same way on both sides of the origin.
    whole, _rest = divmod(abs(offset), width)
    return whole if offset >= 0 else -whole


def bucket_bounds(index, width, origin=0):
    """Half-open ``(start, end)`` of window ``index``.

    >>> bucket_bounds(2, 60)
    (120, 180)
    >>> bucket_bounds(-1, 60, origin=1000)
    (940, 1000)
    """
    _check_width(width)
    _check_int("index", index)
    _check_int("origin", origin)
    start = origin + index * width
    return start, start + width


def bucket_start(ts, width, origin=0):
    """Start of the window that contains ``ts``."""
    return bucket_bounds(bucket_index(ts, width, origin), width, origin)[0]


def _grouped(events, width, origin):
    """index -> list of values ordered by timestamp (stable for equal ts)."""
    _check_width(width)
    indexed = []
    for position, (ts, value) in enumerate(events):
        indexed.append((ts, position, value))
    indexed.sort(key=lambda item: (item[0], item[1]))
    groups = {}
    for ts, _position, value in indexed:
        groups.setdefault(bucket_index(ts, width, origin), []).append(value)
    return groups


def aggregate(events, width, origin=0, fn=sum):
    """Apply ``fn`` to the values of each window.

    >>> aggregate([(5, 1), (65, 2), (10, 3)], 60)
    {0: 4, 1: 2}
    >>> aggregate([(70, "b"), (61, "a")], 60, fn="".join)
    {1: 'ab'}
    """
    groups = _grouped(events, width, origin)
    return {index: fn(values) for index, values in sorted(groups.items())}


def count_by_bucket(timestamps, width, origin=0):
    """Number of timestamps per window.

    >>> count_by_bucket([1, 2, 61], 60)
    {0: 2, 1: 1}
    """
    return aggregate(((ts, 1) for ts in timestamps), width, origin, fn=len)


def fill_gaps(buckets, default=0):
    """Dense, index-ordered view of a sparse ``index -> value`` mapping.

    >>> fill_gaps({3: 7, 1: 2})
    [(1, 2), (2, 0), (3, 7)]
    """
    if not buckets:
        return []
    lo, hi = min(buckets), max(buckets)
    return [(i, buckets.get(i, default)) for i in range(lo, hi + 1)]


def resample(events, width, origin=0):
    """Totals per window as ``(window_start, total)``, zero-filled.

    >>> resample([(5, 1), (130, 2)], 60)
    [(0, 1), (60, 0), (120, 2)]
    """
    totals = aggregate(events, width, origin, fn=sum)
    return [(bucket_bounds(i, width, origin)[0], total) for i, total in fill_gaps(totals, 0)]


def span(events, width, origin=0):
    """``(first_start, last_end)`` covered by the non-empty windows, or None.

    >>> span([(5, 1), (130, 2)], 60)
    (0, 180)
    """
    indices = [bucket_index(ts, width, origin) for ts, _ in events]
    if not indices:
        return None
    first = bucket_bounds(min(indices), width, origin)[0]
    last = bucket_bounds(max(indices), width, origin)[1]
    return first, last
