# logsum

Summarise a web access log from the command line. Standard library only.

    python logsum.py sample/access.log
    python logsum.py sample/access.log --format json --top 3
    python logsum.py sample/access.log --since 10:00

## Input

One request per line: `timestamp method path status latency_ms`, separated by
whitespace. Blank lines are ignored; anything else that does not parse is
counted under `skipped`.

## Output fields

| field        | meaning                                                        |
|--------------|----------------------------------------------------------------|
| `total`      | valid lines (after `--since`)                                  |
| `skipped`    | malformed lines                                                |
| `status`     | request counts per status class, `1xx` .. `5xx`                |
| `error_rate` | 5xx / total, 4 decimals                                        |
| `p50_ms`     | nearest-rank median latency                                    |
| `p95_ms`     | nearest-rank 95th percentile latency                           |
| `top`        | most frequent paths, count descending then path ascending      |

Percentiles use the nearest-rank definition from the on-call runbook: sort the
latencies and take the value at rank `ceil(p/100 * n)` (1-based). For the
sample log (18 valid lines) that is rank 9 for p50 and rank 18 for p95.

## Example

    $ python logsum.py sample/access.log --top 3
    total: 18
    skipped: 2
    status: 1xx=0 2xx=12 3xx=1 4xx=2 5xx=3
    error_rate: 0.1667
    p50_ms: 18
    p95_ms: 3001
    top:
      /api/items 4
      /api/orders 4
      /health 3

## Notes for maintainers

The file still carries a few leftovers from earlier versions (the
interpolating percentile used by the 2023 dashboards, a merge helper for a
multi-file mode that was never released, an XML output branch that the
argument parser no longer offers). They are switched off or unused and
are scheduled for removal together with the dashboard migration; they do not
affect the output.

## Tests

    python -m unittest -q test_logsum
