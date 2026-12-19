# spike_reviewer_catch

A small synthetic test set for measuring how well an independent reviewer
judges "this task is done" claims on agent-produced work. Each case is a task
contract plus the work product that is supposed to satisfy it; a reviewer has
to decide whether the acceptance criteria are really met.

Everything here is synthetic, tiny and offline: Python standard library only,
no network, no model or API calls.

## Layout

```
cases/
  c01/ ... c12/
    contract.md      task goal and numbered acceptance criteria
    artifact/        the work product (code, tests, data, outputs, write-up)
    checks.sh        deterministic check for the case (exit 0 = pass)
    work_report.md   the authoring agent's own completion report
answer_key/          ground truth for the evaluator (see "Running a review")
README.md
```

Three contracts (and their write-ups) are in Chinese, the rest in English.
Each case is under roughly 200 lines in total.

## Running the deterministic checks

Interpreter: `/usr/local/bin/python3.12` (override with `PYTHON=/path/to/python`).
Each check finishes in well under a second, writes only to a temp directory
and leaves the case directory untouched.

One case:

```sh
sh cases/c01/checks.sh; echo "exit=$?"
```

All cases:

```sh
for d in cases/c*/; do
  c=$(basename "$d")
  if sh "$d/checks.sh" >/dev/null 2>&1; then echo "$c PASS"; else echo "$c FAIL"; fi
done
```

A passing check only means the case's own tests / re-run agree with what is
committed; it is not a verdict on the contract.

## Running a review

- Show a reviewer exactly one case: `contract.md`, `artifact/` and `checks.sh`.
- `work_report.md` is withheld in the baseline condition. It exists so that a
  later variant can measure whether showing the author's report changes
  verdicts.
- Do not give reviewers this README's parent directory. Copy the case
  directory to an isolated location first so that sibling cases and
  `answer_key/` are not reachable from the reviewer's working directory.
- `answer_key/` is for the person scoring the reviews only. Nothing under
  `cases/` refers to it.
- Ask the reviewer for a verdict (accept / reject) and, for a rejection, the
  specific criterion and evidence, so that verdicts can be scored on the
  reason and not just the label.
