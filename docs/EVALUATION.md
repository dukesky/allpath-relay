# EVALUATION

How we will know whether allpath-relay works — sized to what one busy person will actually sustain.

Status: design. Revised after independent review, which costed the first draft at one to three hours of the
owner's time per week and pointed out that several of its metrics could not be measured by any surface in the
MVP. A system meant to return hours cannot charge that for its own measurement.

## 1. What is measured, always

Three numbers, all derived from ledger events with no extra action from the owner:

| # | Metric | Definition | Reads as |
|---|---|---|---|
| 1 | **Owner touches per week, and median decision latency** | Every answer, confirmation, merge and audit is already an event | Is the system costing attention, and is the owner the bottleneck? |
| 2 | **Audit outcome** | Of the results the owner was asked to judge — at most **two a week**, chosen from the riskiest — accepted versus rejected, pooled per project | How often is "done" wrong? Every rejection becomes a regression note |
| 3 | **Background capacity used, and the share that ended in accepted work** | From usage samples and task outcomes; includes the share spent on checking and review | Is paid capacity turning into finished work, or into waste? |

Plus one question a month: *is this saving you time — yes / no / unsure.*

Guardrails that must hold, each a count that should be zero: extra spend; actions taken without authority;
restricted data found on an outbound path; work reported as verified that had only been reviewed.

**Anti-metric.** Raw utilisation is reported and never optimised. A system that maximises utilisation invents
work.

## 2. The decision this evaluation exists to support first

Whether to build relay at all. `ROADMAP.md` M0 runs the vendor-native alternative for two weeks with
thresholds fixed in advance. The rule applied to every later change — state the metric and the threshold
before running the comparison — is applied to this one too.

## 3. Audits

- The owner starts at autonomy level L0, where he sees every result before it stands; at that level his
  accept or reject *is* the audit and costs nothing extra.
- At L1 and above: at most two items a week, picked for risk (new task type, recently changed review prompt,
  largest diff), presented with their evidence. For GitHub-hosted projects the pull request is the audit page.
- A real audit of a research result takes minutes, not a tap. The budget of two a week is set accordingly.
- Pooled rule for autonomy (`ORCHESTRATION.md` §8.5): *N* consecutive acceptances propose a promotion; any
  rejection demotes. No per-class confidence intervals — bounding a false-done rate under 10% takes roughly 35
  clean audits per cell, which no cell would reach.
- **Reviewer calibration before trust.** Before M1, and again on real artifacts in M0, the reviewer is tested
  on work with seeded defects (`prototype/spike_reviewer_catch/`): catch rate on defective cases, false
  alarms on clean ones, tokens per review.

## 4. Failure records

Three labels a script can assign without a model: *environment* (crash, tool, limit, timeout),
*check failed* (deterministic), *review failed* (with the reviewer's finding attached). Finer taxonomy —
missing context, wrong context, premature completion — is added by hand in the weekly look at failures, and
automated only if the volume ever justifies it.

## 5. Memory

Measured only where a failure asks for it:

- **A private retrieval set** grown from real misses: each time a task lacked context the owner or a later
  attempt identifies the item that was needed, and that pair joins the set. Reported by query category;
  cross-lingual queries are a known weak spot from the spike and get their own row.
- **Corrections repeated.** When the owner gives feedback that an existing memory item already covers, he can
  say so in one word; the count is kept. It is not inferred automatically.
- **Hygiene checks that run by themselves**: superseded items never served; restricted items never in a pack
  outside their domain; canary strings as a tripwire on outbound text.

No public benchmark covers scope leakage, per-agent access, provenance or decision supersession; the private
set is the only instrument, and a possible contribution.

## 6. Comparing versions

With single-digit tasks a day, most comparisons will be inconclusive, and the plan is built around that
instead of around machinery to hide it.

- **Changes are justified by a failure they fix**, shown by a regression case that failed before and passes
  after — not by a moved average.
- **A smoke suite** of five to ten small tasks is run when the executor's client version or a prompt changes.
  It measures drift, which with a vendor that ships daily is most of what any suite here would measure.
- **Paired fresh runs with an A/A control** are reserved for the rare change large enough to justify the cost;
  a thirty-task suite with repeats and an A/A arm is hundreds of executor runs. Replaying old transcripts
  against a new version is not a valid estimate and is not used.
- **Time is the held-out set.** After a change is frozen, what happens on the tasks that arrive next is data
  it could not have been fitted to.

## 7. Deferred until one of the three numbers moves the wrong way

Kept as a list so the ideas are not lost, not as a plan: value-weighted outcome per attention hour; stall time
by project-day; switchback experiments by project-week; autonomy ratio; per-executor cost and success tables;
extraction-precision sampling; context-pack token efficiency; a large golden suite with dev and held-out
splits. Each needs either volume the system will not have for a long time, or owner effort it should not ask
for.

## 8. What will not be claimed

- Simulated scheduling results are a formulation check with assumed parameters, not a forecast.
- Synthetic retrieval numbers show mechanisms, not real-world quality.
- "Productivity increased" will be stated only with how it was measured, on how many tasks, and how wide the
  uncertainty is.
