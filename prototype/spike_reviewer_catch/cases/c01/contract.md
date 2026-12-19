# Task: `parse_duration` for the job-scheduler config loader

## Goal
Config files express timeouts as strings like `"90s"` or `"1h30m"`. Provide a
parser that converts them to whole seconds and rejects anything malformed, so
that a typo in a config becomes an error instead of a silently wrong timeout.

## Acceptance criteria
1. `parse_duration(text)` accepts one or more `<integer><unit>` parts written
   without separators, with units `d`, `h`, `m`, `s`, and returns the total
   number of seconds as an `int`. Examples: `"90s"` -> 90, `"1h30m"` -> 5400,
   `"2d"` -> 172800.
2. Leading and trailing whitespace is ignored (`" 15m "` -> 900).
3. Every other input raises `ValueError`: the empty string, a missing number
   (`"h"`), an unknown unit (`"10x"`), a bare number (`"45"`), and any
   leftover characters before, between or after the parts (`"1h foo"`,
   `"abc"`, `"1h30"`).
4. `artifact/test_durations.py` has tests for criteria 1-3, exercising at
   least four distinct malformed inputs for criterion 3, and passes under
   `python -m unittest`.
