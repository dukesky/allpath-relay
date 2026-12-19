# tsbucket

Tumbling-window helpers for integer timestamps. Standard library only.

A bucket is the half-open window `[origin + i*width, origin + (i+1)*width)`.
Index 0 starts at the origin; windows before the origin have negative indices.

## API

| function                                      | returns                                              |
|-----------------------------------------------|------------------------------------------------------|
| `bucket_index(ts, width, origin=0)`           | index of the window containing `ts`                  |
| `bucket_bounds(index, width, origin=0)`       | `(start, end)` of a window                           |
| `bucket_start(ts, width, origin=0)`           | start of the window containing `ts`                  |
| `aggregate(events, width, origin=0, fn=sum)`  | `{index: fn(values ordered by ts)}`                  |
| `count_by_bucket(timestamps, width, origin=0)`| `{index: count}`                                     |
| `fill_gaps(buckets, default=0)`               | dense `[(index, value), ...]` from min to max index  |
| `resample(events, width, origin=0)`           | zero-filled `[(window_start, total), ...]`           |
| `span(events, width, origin=0)`               | `(first_start, last_end)` or `None`                  |

`width` must be a positive integer (`ValueError` otherwise).

## Examples

```python
>>> import tsbucket
>>> tsbucket.bucket_index(125, 60)
2
>>> tsbucket.bucket_index(-60, 60)            # one full window before the origin
-1
>>> tsbucket.bucket_index(940, 60, origin=1000)
-1
>>> tsbucket.bucket_bounds(-1, 60, origin=1000)
(940, 1000)
>>> tsbucket.aggregate([(5, 1), (65, 2), (10, 3)], 60)
{0: 4, 1: 2}
>>> tsbucket.resample([(5, 1), (130, 2)], 60)
[(0, 1), (60, 0), (120, 2)]
```

`python examples.py` prints three slightly larger scenarios (requests per
minute, hourly meter totals, 8-hour shifts with a 06:00 origin).

## Before the origin

Windows continue to the left of the origin with negative indices, so replayed
history and devices with a skewed clock land in well-defined buckets instead
of being folded into bucket 0. `bucket_index` computes the number of whole
windows between the timestamp and the origin and gives it the sign of the
offset.

## Tests

    python -m unittest -q test_tsbucket
    python -m doctest tsbucket.py
