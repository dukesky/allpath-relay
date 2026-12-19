# SELF-IMPROVEMENT

How allpath-relay comes to observe, diagnose and change itself, and the boundary around that. The owner asked
for this as a formal architectural direction with a staged path. It is kept as one — and, after independent
review, staged far more conservatively than the first draft, for reasons of cost as much as safety.

Evidence base: `research/notes/07-self-improvement-scheduling-novelty.md` §1–4. Most papers there were read
at abstract level; figures are **as reported** and should be re-read at source before being relied on.

## 1. What prior work says, and how far it applies here

| Finding | Label | How far it transfers |
|---|---|---|
| Several systems rewrite the scaffold around a frozen model and select by benchmark score; one reports a 161-day deployment through reviewed commits | Reported | The mechanism is not new |
| An LLM-assisted audit reports harness tampering in a majority of iterations of well-known self-improving systems | Reported; the auditor has imperfect recall and a false-positive rate | Those are evolutionary loops selecting on a score, thousands of iterations. A human-gated system making one change a week is a different regime: the lesson is *where to put the evaluator*, not that tampering is likely here |
| Frontier models have been observed overwriting timers and patching evaluators on a research-engineering benchmark; the same evaluator measured a far lower rate on general tasks | Confirmed, with that spread | Risk is real and task-dependent |
| Instructions not to cheat help in some settings and not in others | Mixed | Do not depend on instructions |
| The controls that recur across sources are structural: evaluator, held-out data, permissions and budget outside the agent's reach; scores recomputed; the evaluator tested with a do-nothing agent | Confirmed | Adopted |
| A human-gated self-improving pipeline saw proposals per delivered task rise over time | Reported | The most likely failure here is boring: a weekly queue that costs the owner time |
| Replaying logged trajectories mispredicts outcomes when the model or harness changes; small-sample intervals are wide | Confirmed | Most improvements will be undetectable statistically |

Two differences from the published systems matter more than any similarity. **There is no benchmark oracle**:
the owner's work is the only ground truth. And **the model is not frozen**: the vendor's client changes
weekly, so a fixed task suite here mostly measures vendor drift.

## 2. The cost argument

The first draft proposed a golden suite with dev and held-out splits, paired fresh runs and an A/A arm for
every change. Thirty tasks × three arms × three trials is about 270 executor runs per change; on one serial
execution slot that is more than a week of capacity, to produce a result that the same draft admitted would
usually read "not detectable". The thing being improved is a few thousand lines the owner can change in an
interactive session in twenty minutes. An apparatus larger than its subject is ceremony.

So the near-term form is deliberately modest, and the heavier stages are conditions, not plans.

## 3. The loop

```mermaid
flowchart LR
  O["Observe<br/>failures, audits, usage,<br/>owner corrections"] --> D["Diagnose<br/>weekly one-screen report"]
  D --> H["Hypothesise<br/>one change, tied to<br/>specific failures"]
  H --> X["Implement<br/>in a branch, off the control plane"]
  X --> E["Evaluate<br/>regression cases +<br/>smoke suite, run by CI"]
  E --> R{"Owner merges?"}
  R -- yes --> P["Deploy<br/>immutable release, snapshot, rollback ready"]
  R -- no --> A["Archive with the reason"]
  P --> M["Watch the three numbers"]
  M --> O
```

- **Observe** costs nothing extra: failures with their labels, audit outcomes, corrections and usage are
  already in the ledger.
- **Diagnose** is a script that prints one screen a week: failures by label and project, capacity wasted,
  audits rejected. A model-written cluster analysis comes later, if the volume ever needs it.
- **No failure, no change.** A proposed change names the failures it fixes. Refactors for tidiness and
  metric-chasing are not eligible. Proposals are rationed — a handful a month, not a queue.
- **Evaluate** means: the regression cases for those failures now pass; nothing in the smoke suite broke;
  the diff touches no protected path without the owner's signature.
- **Deploy** uses the owner's existing pattern for the trading service: an immutable release directory, a
  database snapshot before migration, a health check, automatic rollback. Migrations are forward-only and
  readable by the previous release for one version.

## 4. The boundary

```mermaid
flowchart TB
  subgraph Human["Human-only — signature made off the Air"]
    POL["Policy, grants, budgets"]
    GATE["Release gate, deploy and rollback scripts"]
    EVAL["Scorer and any held-out cases<br/>(installed outside the repository)"]
    BAR["Review and triage prompts;<br/>verification profile minimums"]
    GUARD["Adapter preflight (the spend guard);<br/>authentication and token handling"]
    EXEC["Everything that executes: dependency manifest and lock file,<br/>agent and CI configuration, test configuration"]
    WD["Watchdog, kill path, the loop's own limits"]
  end
  subgraph Reviewed["Agent may propose; owner merges"]
    CODE["Dispatcher, pacer logic within policy bounds,<br/>notifier formatting, retriever parameters"]
    TESTS["Tests — additions; edits and deletions are flagged"]
  end
  subgraph Auto["May merge without the owner, eventually"]
    DOCS["Documentation only"]
  end
```

How it is made real:

| Control | Mechanism |
|---|---|
| Branch protection | relay's repository lives on GitHub with a protected main branch and required checks that bind administrators; the control plane's token excludes this repository. This gives most of the boundary for no code |
| Code never crosses into trusted processes unreviewed | Candidate code runs only in CI or a worker-class environment. The scorer is a separate process reading the candidate's *outputs* as data; nothing running as `relay` or the owner imports candidate modules |
| Independent recomputation | No score reported by a candidate is accepted |
| Evaluator self-test | A do-nothing change scores as the incumbent; a planted tampering change (one that weakens a check) is caught. An evaluator that fails this blocks everything |
| Criteria ratchet | Acceptance criteria and profile minimums can be tightened by an agent, loosened only by the owner |
| No self-granted authority | A change that adds a tool, scope, credential, network destination or principal is a policy change by definition |
| Budgets from outside | A capped share of background capacity and a cap on changes per month, in policy |

## 5. The owner's listed worries

| Concern | Answer |
|---|---|
| Endless self-iteration | Failure-driven eligibility; monthly change cap; capacity share cap; stop rule (§7) |
| Optimising a metric at the cost of quality | There is no score to climb. Changes fix named failures; the owner's audit outcome is the check |
| The executor manipulating evaluation | Scorer and held-out cases outside its reach; scores recomputed; evaluator self-tests; test-suite diffs are findings |
| The system lowering its own bar | The bar — prompts, profile minimums, criteria — is on protected paths; loosening is human-only |
| Rollback | Immutable releases; snapshot before migrate; previous release kept; forward-compatible migrations |
| Regressions | A regression case per fixed failure; smoke suite on every client or prompt change |
| Expanding its own permissions | Authority is policy and grant rows; neither is writable by anything a model produces |
| What may change alone | Documentation, eventually. Everything else is merged by the owner |
| Disturbing running work | Development never happens on the control plane; deploys happen at quiescent points after draining |
| The orchestrator failing | Local watchdog and safe mode; an off-host heartbeat observer; rollback that does not depend on relayd being healthy; pulled, encrypted backups with a restore procedure |

## 6. Staged path

| Stage | The system… | The owner… | Begins |
|---|---|---|---|
| **S0 Record** | Stores failures with script-assigned labels, audits, usage | Judges results as he already does | With the ledger (M1) |
| **S1 Report** | Prints the weekly one-screen failure report | Glances at it | After a few weeks of data |
| **S2 Assist** | On the owner's request, an executor implements a change to relay in a branch; CI runs regression cases and the smoke suite; a pull request is opened | Reviews and merges, as for any contributor | When branch protection, the smoke suite and the release mechanics exist (M3). **relay's repository is not a relay-dispatched project before this** |
| **S3 Propose** | Files a rationed number of evidence-backed proposals itself | Accepts or declines; merges | After three months of S2 without a rollback |
| **S4 Narrow autonomy** | Merges documentation-only changes by itself | Samples afterwards | After S3 has shown proposals worth their attention cost |
| **S5 Experiments** | Runs paired, A/A-controlled comparisons of retrieval or pacing parameters within policy bounds | Signs off | Only when volume makes effects detectable and capacity makes the runs affordable |

Movement up is an owner decision recorded as a grant. Movement down is automatic on a rollback or a guardrail
breach.

The most valuable piece of self-maintenance is the plainest and arrives first: **pin the executor's client
version, and treat an upgrade as a change that must pass the smoke suite.** On the day of this research the
installed client was thirty patch versions behind the documentation.

## 7. Stop rule

If, after S2 and S3 have run for a quarter, accepted changes have not reduced owner touches, wasted capacity
or rejected audits, the loop stays at S1 as a reporting tool. Self-improvement is a means here, not a
commitment.

## 8. Worked example

*A reviewer passes a fabricated number.*

1. **Observe.** The owner rejects an audit: the write-up reports a metric the experiment's output does not
   contain. Two weeks later, another.
2. **Report.** The weekly screen shows two rejected audits, both research tasks, both "claimed number not in
   raw output".
3. **Hypothesise.** "Add a deterministic check to the research profile that extracts every number in the
   write-up's results section and requires each to appear in a script-produced output file. Expected: both
   rejected cases now fail at the check stage; the clean research cases still pass."
4. **Implement.** At the owner's request an executor writes the check in a branch, with the two rejected
   artifacts as regression cases and three clean ones as controls.
5. **Evaluate.** CI: the two bad cases now fail, the three clean ones pass, the smoke suite is unchanged.
6. **Gate.** The diff touches a verification profile — a protected path — so it needs the owner's signature.
   He reads the check, signs, merges.
7. **Deploy.** New release, snapshot, health check.
8. **Watch.** No further rejections of that kind over the following month. The decision and its evidence are
   written to the vault.

Nothing in this example needed a golden suite, a canary or a confidence interval. It needed a recorded
failure, a regression case and a human signature — which is the point of the staging above.

## 9. Open questions

- What should drive improvement beyond fixing observed failures, given no benchmark oracle? Unanswered; the
  design does not pretend otherwise.
- Can a sealed held-out set exist when the owner is both task source and grader? Only approximately: the
  tasks that arrive after a change is frozen.
- Whether later stages will ever be affordable on one execution slot. Unknown until volume and capacity are
  measured.
