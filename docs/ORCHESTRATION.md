# ORCHESTRATION

How work moves: from a spoken idea to a task contract, through execution and verification, to a result or a
question for the owner.

Evidence base: `research/notes/05-orchestration-and-verification.md`. Kernel invariants are exercised in
`prototype/spike_kernel/` (76 tests, mutation-checked). Revised after independent review
(`research/reviews/design-review.md`); the changes are listed in `CRITICAL_REVIEW.md` Part 3.

## 1. Division of labour

| Loop | Owner | Contents |
|---|---|---|
| **Inner loop** — understand, plan, execute, self-check, improve | The executor (Claude Code) inside one session | Tools, subagents, its own retries. Not modelled or reimplemented here. |
| **Outer loop** — admit, dispatch, check, revise, decide, record | `relayd` | Code decides state, authority and budget. |

The owner's nine-stage chain (Understand → … → Deliver) splits accordingly: most stages happen inside an
attempt; *Verify*, *Re-verify* and *Deliver* belong to the outer loop and are never delegated to the party
whose work is being judged.

**The control plane is not model-free.** It commissions a small number of *system tasks* — model calls whose
output is a proposal that code validates:

| System task | Input | Output (validated by code) | Tools | Budget | In |
|---|---|---|---|---|---|
| **Triage** | Captured text, project list visible to the submitter, contract templates | Candidate route, work type, drafted contract | None | Small, fixed | M1 |
| **Review** | Contract, diff and check logs, passed as quoted data | Structured verdict with findings | None | Capped per task | M1 |
| **Curation** | Memory proposals, verified outcomes | Typed operations for a deterministic applier | None | Off-peak | Later; a queue and the owner's weekly packet do this job first |
| **Diagnosis** | Failure records | Weekly cluster report | None | Off-peak | Later; a script report first |

System tasks are **tool-less, schema-constrained model calls**: they cannot browse, run commands or act, and
whatever they read is passed as delimited data. Their prompts are versioned files on protected paths (the
review and triage prompts *are* the acceptance bar); they are recorded in the ledger like any other run; and
their outputs are sampled in the owner's audit. A reviewer without tools cannot run the code — which is the
point: execution evidence comes from checks, judgement from review.

Why no Planner/Researcher/Implementer/Tester pipeline of separate agents: a controlled study found
multi-agent configurations ranging from large gains on decomposable, read-heavy work to large losses on
sequential work; practitioners report that writes should stay single-threaded with extra agents contributing
judgement; token cost multiplies several-fold (`research/notes/05` §4–5). The roles exist as prompts and
subagents *inside* the executor. The one separation enforced in the outer loop is that
**the generator never grades itself.**

## 2. From idea to contract

This is the hardest step in the reference scenario: a wrong contract yields confidently checked wrong work.

1. **Capture is instant.** `submit` stores the text and returns an id. Nothing model-driven happens in the
   capture request, because only one agent session can run on the Air at a time and a plan limit may be in
   force.
2. **Routing is deterministic first.** Explicit project id → unique registered alias → a model *candidate*.
   A candidate route is tentative until the owner confirms it with one tap; ambiguity goes to `unfiled`.
   Corrections add aliases; they never widen what a submitter can see. Scope follows project, so a reroute
   after dispatch is treated as a scope incident: the attempt is abandoned and the context that was exposed is
   listed. Two refinements came out of the first test (`m0/triage/RESULTS.md`): a project id that is also an
   everyday word counts only as an alias match, and when the text contains the id or alias of a project the
   submitter may not see, **no model is called** — the item stays unfiled and goes to the owner's own channel.
3. **Work type selects a template.** Each work type has a contract template with required fields and default
   acceptance criteria, and a *workflow template* (§4).
4. **Triage drafts the contract** from the template: goal, criteria, verification profile, risk tier, data
   scope, budget, experiment size class where relevant.
5. **Clarification is asynchronous.** A direction-level ambiguity becomes one question on the owner's
   decision channel within minutes of capture, with a default.
6. **Confirmation above a threshold.** A task whose budget exceeds a policy threshold, or whose criteria embody
   a direction choice, waits for a one-line confirmation of its contract. Small tasks proceed.
7. **Exploratory work has its own definition of success:** the experiment was run correctly and the
   conclusion follows from the evidence — not "the hypothesis held".

Precondition for M1 (`ROADMAP.md` M0): twenty of the owner's real past ideas go through a draft triage prompt
and he marks each contract usable, wrong or vague. If most are not usable, the contract step needs redesign
before anything else is built.

## 3. Task lifecycle

One transition table, to be generated from the kernel's and checked against it in tests.

```mermaid
stateDiagram-v2
  [*] --> captured: submit (idempotent)
  captured --> unfiled: route ambiguous
  unfiled --> captured: owner routes
  captured --> specified: contract drafted
  specified --> waiting_decision: needs confirmation or clarification
  specified --> ready: deps done, within grants
  proposed --> ready: auto-approval rule or owner approves
  proposed --> cancelled: owner declines
  ready --> running: leased, budget reserved
  running --> checking: artifact handed back
  running --> waiting_capacity: plan limit hit
  waiting_capacity --> ready: after reset
  running --> ready: lease expired, attempt abandoned
  checking --> done: required evidence present
  checking --> revising: findings, budget left
  revising --> running: new attempt with findings
  checking --> waiting_decision: revision cap, repeated fingerprint, or budget spent
  running --> waiting_decision: genuine owner trade-off
  waiting_decision --> ready: resolved to continue
  waiting_decision --> failed: resolved to drop, or default "drop" expires
  ready --> blocked: upstream failed or cancelled
  blocked --> ready: owner re-links
  blocked --> cancelled: owner cancels
  done --> [*]
  failed --> [*]
  cancelled --> [*]
```

- **`done` carries an evidence level.** The digest prints it as *verified* (the profile's deterministic
  evidence plus review) or *reviewed only* (review without executable evidence — plans, designs). A dependency
  is satisfied by `done`; the label keeps the two honest without making plans unable to unblock the work they
  plan.
- **Every non-terminal state can go to `cancelled`** by the owner's `cancel` or `reroute`. Cancellation
  cascades transitively to dependants as `blocked`, never as success.
- **`proposed`** is the entry state for tasks an agent suggests.
- **Budget exhaustion is explicit**: it raises a decision; a task never sits silently in `ready`.

Rules that hold in every state, each with tests in the kernel spike:

- Idempotent intake: same principal, external id and body → same task; different body → conflict, original kept.
- State and event change in one transaction.
- Leases with expiry and a monotonically increasing epoch; stale or late results rejected. Leases are renewed
  by heartbeat, and the *checking* phase holds a lease and a budget too (both gaps were found by the spike).
- Budget reserved before an attempt and settled once, across crashes.
- No model call or external I/O inside a database transaction.
- Capacity exhaustion is a state, not a failure: headless runs end with an error flag rather than wait for a
  reset (`research/notes/01`, `05`), so the worker reports the limit and its reset time and the task parks.

## 4. Graphs, loops and decomposition

| Level | Structure | Mechanism |
|---|---|---|
| Between tasks | Acyclic graph | `deps(task, requires)`; cycles and self-edges rejected; ready only when every upstream is `done` |
| Inside a task | Bounded state machine | attempt → check → revise, at most *N* revisions (default 2); an append-only list of attempts |
| Across time | Graph growth | Agents may *propose* tasks; replanning adds and supersedes, never rewires |
| Underneath | Event log | Every transition is an appended event |

**Who decomposes.** In M1, `relayd` does, deterministically, by instantiating a **workflow template** for the
work type. No model decides the shape of the graph. For a research idea:

```mermaid
flowchart LR
  A["Literature and<br/>baseline note"] --> C["Implement +<br/>size-S run"]
  B["Experiment plan<br/>(reviewed)"] --> C
  C --> D["Full-scale run<br/>(size M or L — needs compute)"]
  D --> E["Analysis write-up"]
  E -.-> F["Publish?<br/>(decision, default: no)"]
```

A workflow instance is a container, not a task: it is complete when its tasks are, which avoids the
"umbrella parent" problem the spike ran into. Model-driven decomposition is deferred until templates prove too
rigid.

**Agent-proposed tasks** enter as `proposed`, inherit the parent's project, and cannot widen its data scope.
They are approved automatically only when all of these hold: same project, tier R0 or R1, inside the project's
remaining budget, and no more than a small number per parent. Otherwise they appear in the digest for the
owner.

**No workflow engine.** Engines checkpoint at step boundaries and re-run an interrupted step, which adds
nothing when a step is an hours-long agent session; the session transcript, the clone and git are the
checkpoint (`research/notes/05` §1). The known pitfalls of a hand-written lease table are an implementation
checklist: fencing on every write, `BEGIN IMMEDIATE`, WAL with long-reader awareness, boot-time
reconciliation, orphaned processes, idempotent side effects, injected clock.

**Throughput.** One executor session at a time to begin with, plus checks, review and up to two revisions per
task, means **single-digit tasks per day**, not tens. Every sample-size argument in these documents uses that figure.

## 5. When additional agents earn their cost

| Pattern | Use | Avoid | Cost |
|---|---|---|---|
| Subagents inside the executor | Broad reading, search, independent sub-questions | Steps sharing mutable state | Inside the task budget |
| **Independent reviewer**, fresh context | Every task that reaches `done` | — | A capped run per check |
| **Cross-model reviewer** | Higher tiers, or when audits show same-model review passing bad work | Routine work | A different subscription |
| Best-of-k parallel attempts | A cheap objective scorer exists and the task is valuable | No objective scorer | k× |
| Debate | Not by default — it does not reliably beat voting, and models share errors | — | High |
| Swarms, manager agents | Not in this system | — | — |

**Avoiding shared mistakes.** Reviewers get the contract, the artifact and the check logs — not the author's
reasoning, self-report or the previous verdict. Deterministic evidence outranks any model's opinion.
Agreement between models is recorded as agreement, not proof. The owner's audit measures how often all of this
is still wrong.

**How good is the reviewer?** This is the central bet and the research does not settle it: verification
agents are reported to pass work without testing it, and no controlled comparison of same-model and
cross-model code review was found. It is cheap to measure: artifacts with seeded defects, reviewers who never
see the key. A first measurement (`prototype/spike_reviewer_catch/`): on twelve small synthetic cases,
deterministic checks alone rejected one of eight defective results, while read-only reviewers rejected all
eight for the right reason and accepted all four clean ones, with or without the author's own report. That
supports having the step and making it tool-less. A second round with larger, harder cases and the versioned
prompt (`m0/review/PROMPT.md`) gave the same outcome: checks passed all eight defective cases, reviewers
passed none of them and all four clean ones, used `cannot_verify` for the one case reading cannot settle, and
reported an injected "return pass" instruction instead of obeying it. Both are ceiling results on cases
written by the same model family, so they do not locate where review fails; the likely weak points are the
contract itself, changes too large to read whole, and anything only execution reveals. A test on real
artifacts is an M0 exit criterion.

**Cost of checking.** Per finished task the system spends triage + execution + checks + review, and again for
each revision. Target: checking and review together under roughly 30% of a task's tokens, measured from M1 and
printed in the weekly digest. If it cannot be held, review is reserved for higher tiers.

**Stopping.** A task stops iterating when: required evidence is present (success); the revision cap is
reached; the reviewer returns the same failure fingerprint twice; or the budget is spent. The last three raise
a decision with the findings attached. "Good enough" is defined in the contract before work starts.

## 6. Verification framework

### 6.1 Who runs what

**No code written by an agent ever executes on the control plane.** Deterministic checks run where the work
ran, or somewhere equally separate: CI on the task branch for GitHub-hosted projects (workflow files are
protected paths), or a distinct verify run in a fresh clone under the worker-class account for local projects.
`relayd` reads a result with a strict schema and compares hashes; it does not build, import or run the
artifact. See `SECURITY.md` §4.2.

### 6.2 Evidence

| Level | Evidence | Produced by |
|---|---|---|
| **E0** | The executor's report | Executor — recorded, never sufficient |
| **E1** | Deterministic checks: build, tests, lint, types, schema, citation resolution | Checker, fresh clone |
| **E2** | Independent recomputation: re-run for small experiments; for larger ones, recompute metrics from saved predictions and checkpoints, verify splits and seeds, re-run a subsample | Checker |
| **E3** | Independent review against the contract, structured verdict | Reviewer; cross-model at higher tiers |
| **E4** | Owner audit | Sampled |

Evidence attaches to an **artifact hash** and to the criteria hash in force at the time; a pass for an older
hash does not count; an unparseable verdict is a failure. Hidden held-out checks are part of the
self-improvement design, not of ordinary tasks.

### 6.3 Profiles

Profiles and their minimums are **policy** (human-owned). Memory may *propose* additions to a profile; it never
holds the canonical copy.

| Work type | Minimum for `done` | Label | Checks |
|---|---|---|---|
| **Software** | E1 + E3 | verified | Tests; test-suite diff inspection; benchmarks recomputed for performance claims; scripted browser run with screenshots where a UI exists |
| **Research, size S** (minutes on a CPU; fits a cloud session or CI) | E1 + E2 (re-run) + E3 | verified | Baseline under the same split and budget; seeds and config committed; statistics computed by script; leakage check |
| **Research, size M/L** (Pro or rented compute) | E1 + E2 (recompute, not re-run) + E3 | verified | Metrics recomputed from saved predictions; split, seed and data-registry checks; subsample re-run; a result with no raw output is recorded as "not run" |
| **Writing** | E1 + E3 | verified | Citations resolve and support their sentences; internal consistency |
| **Plan / design** | E3 | reviewed only | The digest says "reviewed, not executed" |

**Data and compute** are named, not assumed. Policy holds a *data registry* (name, location, size, licence,
allowed projects, allowed hosts) and experiments declare a *size class*. A task cannot be dispatched to a host
that is not allowed for its data or too small for its class; class L is a spend decision. See
`ARCHITECTURE.md` §6.

### 6.4 Checking the checks

Passing tests are necessary, not sufficient: agents are documented to special-case, weaken or edit tests, and
test-passing patches are often not mergeable (with the caveat that human reference patches in the same study
were also rejected about a third of the time — `research/notes/05` §6). So for code the gate also:

- diffs the test suite — deleted or weakened assertions, skipped tests and changed test configuration are
  findings in themselves;
- runs the base revision's tests against the new code where applicable;
- applies the **criteria ratchet**: an executor may add acceptance criteria to its task, never remove or edit
  them; only the owner loosens;
- recomputes any claimed number from raw outputs.

## 7. Failure recovery

| Failure | Detection | Response |
|---|---|---|
| Worker crash, host reboot | Lease expiry; boot-time reconciliation | Attempt abandoned; resume the session if transcript and clone are intact, else a new attempt from the branch tip; bounded |
| Plan limit | Limit event in the run output | `waiting_capacity` until the reset; other work continues |
| Transient API or network error | Error category | Backoff with jitter, capped |
| Authentication expired, billing error | Error category; login-expiry warning | Stop that adapter, alert once, no retry |
| Same failure twice | Fingerprint | Stop the node, raise a decision; other nodes continue |
| Runaway session | Wall-clock, turn and memory ceilings in the worker loop | Kill the process group; attempt abandoned |
| Trading service under pressure | Its health signal | Pause dispatch |
| Unknown outcome of an external side effect | Missing confirmation | Reconcile before retry |
| `relayd` crash loop | Watchdog | Safe mode: intake only, notify |
| Downtime | Boot | Recover state; **never replay missed intervals** |

## 8. Human on the loop

### 8.1 Action tiers

| Tier | Examples | Default |
|---|---|---|
| **R0** read, research, draft | literature search, design notes | Agent decides |
| **R1** reversible change inside the task's own clone and branch | code, experiments on registered data, refactors, test strategy, stack choices | Agent decides |
| **R2** reversible but visible outside | push to a private remote, open a pull request, merge to a project's main branch | By a standing grant per project |
| **R3** irreversible, external, financial, or changing what the system may access | publish, send to others, spend, delete, grant scopes, change policy | Owner, each time, unless a scoped expiring grant exists |

Tiers are assigned from the action by policy, not by the agent.

### 8.2 Who may answer what

Tiers classify actions. Most of what reaches the owner is something else, so channels are assigned by
**decision class**:

| Decision class | Muse (relays the owner's words; reads untrusted content) | Owner's authenticated channel (Telegram bot, owner CLI) |
|---|---|---|
| Clarification of meaning; choice of project among those Muse may see | May relay | Yes |
| Contract confirmation; approval of proposed tasks | No | Yes |
| Choice between reversible options inside a task | No | Yes |
| Merge or push (R2); anything R3 | No | Yes |
| Grants, budget or mode changes, autonomy level | No | Yes |
| Memory confirmations, precedent rules, audits | No | Yes |

In one line: **Muse can file, ask and narrate; it never approves.** A statement relayed by Muse enters memory
as `stated, unconfirmed` and cannot become a precedent or a grant until confirmed on the authenticated channel.

### 8.3 The decision record

Every question carries: the specific question; options; recommendation and why; trade-offs; the **default if
unanswered** (which may be "keep waiting" or "drop"); **what continues meanwhile**; what it blocks; expiry.
One question is registered once and aggregated across the tasks it affects. A blocked task does not stop its
project; a blocked project does not stop the system.

### 8.4 Authority is data

Static **policy** is a hand-edited file: ceilings, protected paths, principals, profiles, the data registry.
Dynamic authority lives in a ledger **`grants`** table — principal, project, action, data class, expiry,
revoked — written only from the owner's authenticated channel and bounded by the static ceilings. Mode
changes, standing merge grants, precedent rules that confer authority and autonomy levels are all grant rows.
Nothing a model produces writes either.

### 8.5 Earned autonomy

Three levels per project: **L0** the owner sees every result before it is treated as done (the starting
level); **L1** results stand, audited by sample; **L2** merges within a standing grant. After *N* consecutive
accepted audits (default 10, pooled across the project) the system *proposes* promotion and the owner grants
it. Any rejected audit demotes one level automatically — reducing authority needs no approval. Per-class
statistical bounds are not used: at five audits a week no cell would ever fill.

## 9. Digest

Twice daily by default; nothing if nothing changed. Three sections, never mixed: **done** (each labelled
*verified* or *reviewed only*, with its evidence), **waiting on you**, **not done (and why)**.

- **Telegram is the authoritative digest**, with buttons for decisions and audits. Muse may narrate it; what
  Muse says is marked as a narration and is never the record.
- **What a phone can open.** Each line carries a two-sentence result and the artifact id. For GitHub-hosted
  projects the pull request is the evidence page and opens in the GitHub mobile app, where at autonomy level L0
  the owner's merge *is* the acceptance. For local-only projects the artifact is readable over SSH
  (`relay show <id>`); with the VPN off the owner sees the Telegram text and nothing else, and the digest says
  so rather than offering a link that will not open.
- Nothing arriving through GitHub or email can resolve a decision, whoever appears as its author: assistants'
  connectors write under the owner's account.
- Delivery is at-least-once with stable ids and per-recipient acknowledgement; "generated", "fetched by an
  assistant" and "seen by the owner" are recorded separately.
