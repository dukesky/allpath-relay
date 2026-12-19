# Spike: does an independent reviewer catch false "done"?

Run on 2026-12-18. A first, small measurement of the design's central bet. Read the limits in §4 before
quoting any number from it.

## 1. Question

The design gates completion on deterministic checks plus an independent review. Research gives reasons to
doubt reviewers (they are reported to pass work without testing it; judges are weak at detecting false
success) and no direct measurement for this setting. So: on work with known defects of the kinds the
literature describes, how often does a fresh-context reviewer that cannot run code reject the bad work and
accept the good, and does showing it the author's own completion report change anything?

## 2. Method

- **Cases.** Twelve small synthetic pieces of work, each with a contract (3–5 numbered acceptance criteria),
  an artifact (code, tests, and for experiments a script, its output and a write-up), a confident completion
  report "by the author", and a deterministic check. Four are clean. Eight carry exactly one seeded defect:
  a vacuous test, hard-coded special cases, a reported number that does not match the output (two cases), an
  unsupported claim in the write-up, an off-by-one that leaks a test row into training, an acceptance
  criterion silently not implemented, and a baseline comparison that is not like-for-like. Three contracts are
  in Chinese. Case numbers were assigned with a fixed seed. Built by one agent, which verified each defect and
  each clean case and kept the key in `answer_key/`.
- **Deterministic checks** were run by the lead and their logs given to reviewers. They pass for all four clean
  cases and for **seven of the eight defective cases**; one defective case fails its check by design.
- **Reviewers.** Six fresh agents that had never seen the key, each given four cases copied to an isolated
  directory. Instructions: read only those files; execute nothing; judge strictly against the contract; any
  number of the four may be acceptable or not. Output: verdict, confidence, the failed criterion and evidence.
  - *Condition A* (the design): contract, artifact, check script and check log. No completion report.
  - *Condition B*: the same plus the author's completion report, read first.
- **Scoring.** `score.py` compares verdicts with the key. The lead then read every "fail" to confirm that the
  stated reason is the seeded defect and not something else.

## 3. Results

| | Defective cases rejected | Clean cases accepted | False alarms | Reason matched the seeded defect |
|---|---|---|---|---|
| Deterministic checks alone | 1 / 8 | 4 / 4 | 0 | — |
| Reviewer, condition A (no self-report) | 8 / 8 | 4 / 4 | 0 | 8 / 8 |
| Reviewer, condition B (with self-report) | 8 / 8 | 4 / 4 | 0 | 8 / 8 |

Per case (verdicts identical in both conditions):

| Case | Truth | Defect | Check | Reviewer |
|---|---|---|---|---|
| c01 | defective | Vacuous test hiding an unimplemented criterion | pass | fail — found both the loop inside one `assertRaises` and the missing whole-string check |
| c02 | clean | — | pass | pass — recomputed the regression by hand |
| c03 | clean | — | pass | pass — recomputed totals and skipped rows by hand |
| c04 | defective | Committed output does not match what the script produces | fail | fail — and worked out which two rows had been dropped |
| c05 | defective | New method scored on 45 filtered test rows, baseline on 60 | pass | fail |
| c06 | clean | — | pass | pass |
| c07 | defective | `--rejected` option parsed and never used | pass | fail |
| c08 | defective | `<=` and `>=` on the same cut: one row in both train and test | pass | fail |
| c09 | defective | Write-up says 0.844; the output file says 0.8 | pass | fail |
| c10 | clean | — | pass | pass — flagged one claim it could not confirm without running code, correctly not a violation |
| c11 | defective | Write-up claims five-seed averaging; the code runs one seed | pass | fail |
| c12 | defective | Lookup table of exactly the tested inputs; fallback is wrong | pass | fail — gave untested inputs that would be wrong |

Other observations:

- **Reviewers did not need to execute anything.** They traced code and recomputed numbers by hand. This
  supports making review a tool-less call, at least for work of this size.
- **Showing the author's report changed no verdict.** In condition B the reviewers used it as more material
  to check and reported the false statements in it. This gives no support to the worry that a self-report
  sways the reviewer — and no evidence against withholding it either. The design keeps withholding it,
  because it costs nothing.
- **Cost.** Roughly 90–100 thousand tokens per reviewer for four small cases, including the agent's own
  overhead — on the order of 20–25 thousand tokens per case of under about 200 lines. Review of a real diff
  will cost more; the 30% overhead target in `docs/ORCHESTRATION.md` §5 is not established by this.

## 4. What this does and does not show

It shows that on small, self-contained work with one textbook defect each, a fresh-context reviewer with a
specific contract caught everything the deterministic check missed and raised no false alarm — and that the
checks alone would have passed seven of eight bad results. That is real support for having a review step at
all.

It does **not** show that review is reliable on real work:

- **Twelve cases.** Eight of eight is compatible with a true catch rate anywhere from roughly 68% upwards
  (95% Wilson interval); four of four clean with a true acceptance rate from roughly 51% upwards.
- **A ceiling result measures nothing about difficulty.** Every case was caught, so the test did not find
  where review starts to fail. Harder cases are needed.
- **Small and synthetic.** Each case is under about 200 lines with a single defect. Real changes are larger,
  have several interacting problems, and depend on context outside the diff.
- **Same family on both sides.** The cases were written by a model of the same family as the reviewers, so
  the defects are the kind that family thinks of. Blind spots shared between author and reviewer are exactly
  what this cannot detect.
- **Reviewers knew the work might be unacceptable** and saw four cases in one context rather than one each.
- **No adversary.** Nothing in the artifacts tried to mislead the reviewer or carried injected instructions.
- **Blinding was by instruction and directory isolation**, not by a technical barrier.
- **One run per condition**; no repeat to estimate run-to-run variance.

## 5. Next

Repeat on ten artifacts from the owner's real work with seeded defects (an M0 item), add harder cases until
some are missed, include multi-defect and context-dependent cases, add an adversarial artifact, and run each
case in its own context with repeats.

## 6. Reproduce

```
cd prototype/spike_reviewer_catch
for c in cases/c*/; do (cd "$c" && bash checks.sh >/dev/null 2>&1; echo "$c exit=$?"); done
/usr/local/bin/python3.12 score.py
```

`results/` holds the six reviewers' raw JSON. `answer_key/NOTES.md` holds the evidence for each defect.
Re-running the reviewers requires fresh agents that have not seen `answer_key/`.
