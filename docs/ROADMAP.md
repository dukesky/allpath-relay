# ROADMAP

From today's state — a design and four spikes — to a system that does real work. Durations assume part-time
effort with agent help; they are estimates. Revised after independent review: M0 now has preconditions and a
stop rule, M1 is smaller, and the later milestones are conditional.

## Guiding rule

Each milestone leaves the owner with something that works **and** a measurement that says whether the next
one is worth building. The first measurement can say "stop".

```mermaid
flowchart LR
  M0["M0 Preconditions,<br/>tests, native baseline"] --> G{"Build-or-stop<br/>thresholds met?"}
  G -- no --> STOP["Stay on vendor-native + glue"]
  G -- yes --> M1["M1 One loop,<br/>one project"]
  M1 --> M2["M2 Memory, more projects,<br/>second surface"]
  M2 --> M3["M3 Release mechanics,<br/>assisted self-change"]
  M3 --> M4["M4 Only what<br/>the data asks for"]
```

## M0 — Preconditions, tests and a native baseline (about 2 weeks; no relay code beyond scripts)

### Preconditions (the owner's changes to his own environment)

1. Restrict Muse's SSH key on the Air to a forced command on a low-privilege account; same for the trading
   monitor. **Blocker for everything else.**
2. Tailnet policy by device rather than by user; device approval on.
3. Confirm usage credits off; no API key in shell start-up files or plists.
4. Turn off training on interactions in Muse and ChatGPT.
5. Decide where experiments may run and on what data (`DECISIONS.md` H1).
6. Optionally, ask the vendor in writing whether a personal scheduler driving its client on the plan login is
   within ordinary individual use.

### Hands-on tests

The twelve in `INTEGRATIONS.md` §10. Each ends as *works / does not work / works with a caveat*.

### Cheap tests of the two central bets

- **Triage:** twenty of the owner's real past ideas through a draft triage prompt; he marks each contract
  usable, wrong or vague.
- **Review:** artifacts with seeded defects, reviewers that never see the key — first on synthetic cases
  (`prototype/spike_reviewer_catch/`), then on ten artifacts from the owner's real work.

### The experiment, written down

One page, by hand: the actual distillation experiment — dataset, size, models, where the teacher comes from,
expected wall-clock on the Pro. Run the baseline once manually. This turns the compute question into numbers.

### Native baseline (A0+)

Two weeks on one real project using only vendor features and a little glue: capture by Muse or phone into a
backlog file; cloud sessions started from the phone; pull requests; CI; merge in the mobile app; a vault
repository of notes; a short script that refuses to start background work above a usage ceiling. Events are
taken from what these tools already record (commit and PR timestamps, session lists), not from a diary.

### Build-or-stop rule, fixed now

Build M1 **only if**, in those two weeks, at least one of these happened:

| Signal | Threshold |
|---|---|
| Work stalled waiting on something a cross-project ledger or decision queue would have unblocked | 3 or more tasks stalled over 48 hours |
| A result was treated as done and was not | 2 or more |
| Capture failed or was misfiled | More than 1 in 10 |
| A second project or a second assistant could not be brought into the same flow without the owner acting as courier | Observed at all |

If none did, the right outcome of this project is the A0+ setup plus the conventions in these documents, and
perhaps a few hundred lines of glue.

## Milestone 1 as set by the owner on 2026-12-19 — "one front door through Muse"

This section supersedes the build-or-stop gate for M1 (decision D27). The M1 section below remains the fuller
target; this is the first slice of it.

**Done means:** twenty things said to Muse on real days are filed without loss; each reaches the right project
and the right agent or asks; Claude Code and Codex results, and hand-carried ChatGPT results, all appear in the
one digest Muse reads out, each with an honest label; anything needing the owner waits and says so.

| Step | State on 2026-12-19 | Who |
|---|---|---|
| Control-plane skeleton: gate, ledger, routing, rules, digest, worker pull (`m1/`) | Built; 27 tests pass; demo runs with stand-in executors | done |
| Air preflight | Run read-only; 5 high findings (see `m0/OWNER_CHECKLIST.md`) | done |
| Identify and restrict the SSH keys on the Air | Done 2026-12-19: the assistant's key is bound to a fixed list of commands (`m0/air/`); the other key is the owner's own | owner approved; installed and verified |
| Account `relay` on the Air | Open | owner (needs an administrator password) |
| Sign the `claude` CLI in on the Pro; update the Codex CLI | Open | owner |
| Deploy the control plane to the Air; real SSH forced-command test from the Pro | Blocked on the two rows above | me, with go-ahead |
| Muse: new key for relay, standing instruction (`m0/muse-contract.md` v1), three test captures | Blocked on deployment | owner with Muse |
| First real round trip: Muse → Claude Code on the Pro → Muse | Blocked on the rows above | both |
| Twenty real captures over a week; count filed / lost / misrouted | After the first round trip | owner uses it; I count from the ledger |
| Review layer, Telegram bot for decisions, cloud sessions | After the loop works | me |

**Known limits of this milestone, stated in advance:** a ChatGPT chat cannot be started by a program (hand-off
card instead); Muse is not pushed to, it reads; results are `reported`, not checked; executors run only while
the Pro is awake; the rules do not learn by themselves — the owner confirms each one.

## M1 — One loop, one project (about 3 weeks; at most ~3,000 lines)

**Scope**

- Ledger with the kernel invariants, hardened from `prototype/spike_kernel`; `grants` table; append-only,
  hash-chained events.
- Gateway over the CLI (local and SSH); principals `owner`, `muse`.
- Triage as a tool-less call; contract templates for two work types; the fixed research workflow template.
- Execution adapter for cloud sessions; Reader and Builder environments for one project.
- Checks in CI; completion gate reading results; review as a tool-less call.
- Relay's own Telegram bot: digest, decision cards, audit by merge.
- Backstop caps (attempts per day, session-hours per week); `relay doctor`; local watchdog; off-host heartbeat
  observer; pulled encrypted backup.

**Not in M1:** the vault beyond a per-project notes file; usage metering and pacing; worker hosts; the GitHub
mailbox for other assistants; cross-model review; HTTP or MCP transports; any dashboard; **relay's own
repository as a dispatched project**.

**Dogfood:** one software side project and one research project on public or synthetic data.

**Acceptance**

1. An idea dictated to Muse becomes a task with a contract the owner confirms in one tap; with no further
   input a branch exists with code, a small-scale run and a write-up; the digest reports each piece correctly
   as *verified*, *reviewed only* or *not done*, and says plainly that no full-scale experiment was run.
2. A decision waits with a default; unrelated tasks continue; answering on Telegram unblocks exactly its
   dependants.
3. A session that dies, a control-plane restart and a plan limit each recover without duplicate work or a
   false "done".
4. A failed check leads to a bounded revision; a repeated failure fingerprint stops the loop and raises a
   decision.
5. A branch that weakens a test or edits a workflow file is caught.
6. No file a worker could have written is executed by a process owned by `relay` or the owner; `relay doctor`
   fails if a canary in the owner's home is readable.
7. Zero extra spend; the trading service undisturbed.
8. The three core numbers of `EVALUATION.md` §1 are produced from the ledger without owner effort; checking
   and review overhead is reported.

## M2 — Memory, more projects, a second surface (about 4 weeks)

Each item ships only if M1's numbers or failures ask for it.

- Vault v1: typed items with the minimal schema, bilingual keywords, deterministic applier, proposal queue,
  the weekly packet; scoped retrieval; context packs with logging; a one-off import per project from its
  repository and instruction files.
- Decision precedents (exact rule ids, never above tier R1) and routing aliases.
- Usage meter; interactive reserve from history; modes as grants.
- Several projects, serialised per repository.
- The hand-off path for ChatGPT that M0 found to work.
- A worker host on the Pro for local-only projects and size-M experiments.
- Hooks on the owner's own interactive sessions: register start and stop with the ledger, offer a memory
  proposal at the end, `relay adopt` to turn a hand-started session into an attempt.
- Research verification by recomputation for size M.

**Acceptance:** a week in Autonomous mode with no interactive starvation and no extra spend; a hand-off from
ChatGPT reaching the right project without copy-paste, or the documented fallback in use; the private
retrieval set exists with a cross-lingual row; restricted items never in a pack outside their domain.

## M3 — Release mechanics and assisted self-change (about 3 weeks)

- relay's repository on a protected branch with required checks; protected-path list; signatures made off the
  Air.
- Immutable releases, snapshot before migration, health check, rollback.
- A smoke suite of five to ten tasks, run on every executor-client or prompt change.
- Weekly one-screen failure report (script).
- Self-improvement stage S2: on the owner's request an executor implements a change to relay; CI evaluates;
  the owner merges.

**Acceptance:** a deliberately bad change is rejected; a change that weakens a check is caught; a rollback is
exercised end to end; one real, failure-driven improvement has gone through the path.

## M4 — Only what the data asks for

Candidates, none committed: self-proposed changes (S3); documentation-only auto-merge (S4); a dense retrieval
stage if the private set shows a gap bilingual keys do not close; value-density ordering if the backlog
outgrows capacity; a cross-model reviewer if audits show same-model review passing bad work; a dedicated
worker box if always-on local execution proves worth a fixed cost; open-source preparation if the owner
chooses it (history scrub, fictional examples, Apache-2.0, API-key authentication as the default path).

## Dependencies

| Item | Depends on |
|---|---|
| Any unattended work | M0 preconditions 1–4 |
| Building M1 at all | The build-or-stop rule |
| Cloud-session execution | M0 tests 1–3 |
| Muse as entry | M0 test 4 |
| Real experiments beyond size S | The owner's compute and data decision |
| Pacing beyond backstop caps | Usage signals proven; some weeks of samples |
| Self-change by agents | M3 |

## Risks

| Risk | Likelihood | Impact | Response |
|---|---|---|---|
| Vendor changes rules or defaults for plan-authenticated automation | Medium–high | High | Adapter boundary; API-credit pool; ask the vendor; moderate duty cycle |
| Vendor-native features are enough | High | A saving | The build-or-stop rule |
| Cloud sessions cannot be driven unattended as needed | Medium | High | Worker host on the Pro; dedicated box; otherwise interactive-only |
| Review passes bad work | Medium | High | Seeded-defect tests; deterministic checks first; audits; cross-model review if needed |
| Triage produces unusable contracts | Medium | High | M0 test; owner confirmation above a threshold |
| Muse capture is unreliable | Medium | Medium | Telegram and Shortcut |
| The tool becomes the project | High | High | Line budget; "not in" lists; the stop rule |
| Measurement becomes a burden | Medium | Medium | Three ledger-derived numbers; two audits a week |

## Engineering size

| Milestone | Budget | Hardest part |
|---|---|---|
| M1 | ≤ ~3,000 lines; design review if it passes 4,000 | Lease correctness; driving and observing cloud sessions reliably; a triage prompt that produces checkable contracts |
| M2 | +2–3k, item by item | Applier rules; meter calibration |
| M3 | +1–1.5k | Release mechanics that are boring and correct |
