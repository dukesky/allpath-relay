# Native baseline scorecard — two weeks, one project

Purpose: decide whether to build relay at all (`docs/ROADMAP.md`, build-or-stop rule). The thresholds below
were fixed on 2026-12-18, before any data.

## Set-up (vendor features plus glue; no relay)

| Piece | What to use |
|---|---|
| Capture | Dictate to Muse or type on the phone; each idea becomes one line in `BACKLOG.md` in the project repository (template beside this file) |
| Execution | Cloud sessions started from the phone or desktop on a task branch |
| Checking | The repository's CI on the pull request |
| Acceptance | Merge in the GitHub mobile app |
| Memory | A `notes/` folder in the repository; nothing cleverer |
| Usage ceiling | `m0/scripts/usage_guard.py` before starting anything in the background — once test T03 has confirmed the sample shape |

Project chosen: ______________________   Start date: ____________   End date: ____________

## What to record

Nothing by diary. At the end, `git log`, the pull-request list and the backlog file give timestamps for:
idea captured → session started → pull request opened → checks finished → merged or closed. Add by hand only
the four counts below, when they happen — one line each in `INCIDENTS.md`.

## The four signals

| # | Signal | Threshold to build M1 | Count | Notes |
|---|---|---|---|---|
| 1 | A task sat more than 48 hours waiting on something a cross-project ledger or decision queue would have unblocked (not: waiting because I was simply busy and nothing else could move) | 3 or more | | |
| 2 | A result I treated as done turned out not to be | 2 or more | | |
| 3 | An idea I dictated was lost or filed in the wrong place | more than 1 in 10 | / | |
| 4 | A second project or a second assistant could not join the same flow without me carrying context by hand | observed at all | | |

## Also note, without thresholds

- Minutes per day spent steering, roughly: ____
- Share of the week's plan limit used at each weekly reset: ____ %, ____ %
- What I wished existed, in my own words:

## Decision

- [ ] At least one threshold met → build M1, scoped to the signals that fired.
- [ ] None met → stop. Keep this set-up, the conventions in `docs/`, and at most a few hundred lines of glue.

Decided on ____________ by the owner.
