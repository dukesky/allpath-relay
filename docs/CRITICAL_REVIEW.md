# CRITICAL REVIEW

Part 1 reviews the inherited design (the v0.3 design document and v0.2 prototype from the earlier ChatGPT
discussion, kept under `reference/chatgpt-handoff/`). Part 2 reviews the design proposed in this phase, by its
author. Part 3 records what two independent reviewers found in that design, what changed, and what did not.

## Part 1 — The inherited design

### 1.1 What it gets right

It is not a strawman, and the independent review showed that the first draft of the new design had discarded
several of its correct positions. They are restored (see 3.4):

- **Honest status language.** "Reviewed" is not "verified"; "receipt written" is not "owner read it".
- **Code decides; the model advises.** Authorisation, budget and final state are not model outputs.
- **Authorisation as data** — rows with scope, expiry and revocation.
- **Deterministic routing**, with a model only proposing candidates.
- **A fixed research workflow first**, a general graph later.
- **Ledger mechanics**: idempotent intake, leases with epochs, an outbox with acknowledgements, events and
  state in one transaction, reconcile before retrying unknown side effects.
- **An idle scheduler makes no model calls**, and a health check never spends quota.
- **A written contract for the assistant**, and plain words about what a phone cannot open.
- **It never puts agent-written code on the trading host.** Its executor has no tools; an injection can
  produce a bad essay and nothing else. The new design's first draft was worse on exactly this point.

### 1.2 Wrong or unexamined assumptions

| Assumption | Why it does not hold |
|---|---|
| Muse integrates by writing JSON files into a folder on the Mac | Muse runs in a cloud VM and reaches a home machine over the network as a tailnet node; acting on the Mac itself needs the app open. The design flagged the file path as unverified and then built its intake protocol on it |
| A source label or a `[public]` prefix can stand in for authorisation | Known to be forgeable, and much of the security effort compensates for it. An authenticated transport removes the problem |
| The executor is only a text function | Disabling all tools discards the capability — acting and checking in a real environment — that takes the owner out of the loop. (Tool-less calls are right for *triage and review*, where the new design now uses them.) |
| Six calls a day as the control | As the only control it guarantees the stated problem — unused capacity — persists. As a backstop beneath a real meter it is the right idea, and is kept in that role |
| A general DAG is the core of orchestration | A dependency table and a bounded per-task loop suffice at this scale |
| ChatGPT conclusions arrive by manual export | Keeps the owner as courier; alternatives were not investigated |
| "Dot" is a separate assistant | The name now most plausibly refers to a feature inside the ChatGPT account |

### 1.3 Missing

Self-improvement (a core direction of the brief); a memory lifecycle beyond a table and "the last six notes";
verification beyond a second model reading text; any reading of plan utilisation; the owner's attention as a
resource; where experiments run; platform reality — vendor features that already do much of the job, and the
terms that constrain unattended use; a way to evaluate the system itself.

### 1.4 Unnecessary complexity

Hardening a file inbox; fourteen tables and a migration plan for a prototype with three tables and no
production data; a compatibility layer for old tests; Python 3.9 support for an entry point nobody depends on.

### 1.5 Sequencing and verdict

It puts state management first and the valuable capability last. It is a careful design for a *message relay
with good bookkeeping*; the brief asks for an *autonomous work system*. Its ledger discipline, authorisation
model and honesty are kept; its transport, executor model and sequencing are replaced.

## Part 2 — The proposed design, reviewed by its author

### 2.1 Load-bearing assumptions not yet tested

| Assumption | If false | Cheapest test |
|---|---|---|
| Plan-authenticated automation remains permitted and practical | The economic premise fails; background work falls back to a much smaller API-credit pool | Cannot be tested; ask the vendor in writing |
| Compute and data exist for the owner's real experiments | The headline scenario is never delivered in full | An hour: write the experiment down, run the baseline by hand |
| Vendor cloud sessions can be started, observed and finished unattended from a daemon | Execution needs a worker host or a dedicated box from the start | Half a day (M0 tests 1–2) |
| A fresh-context reviewer catches false "done" at a useful rate and cost | The gate is ceremony; autonomy stays at "owner sees everything" | Seeded-defect tests; see 3.5 |
| Triage turns spoken ideas into contracts the owner would sign | Confidently checked wrong work | An hour: twenty real ideas |
| Muse can submit and poll unattended, and capture by voice is reliable | Capture moves to Telegram or a Shortcut | An afternoon, twenty spoken captures |
| The owner will judge two results a week, properly, for months | Quality claims lose their basis | Two weeks in M0 |
| One execution slot can use a meaningful share of a plan week | "Unused capacity" stays unused for a different reason | Three representative runs |
| The design is actually thin | Maintenance becomes the project | The line budget and its stop rule |

### 2.2 Where it is thin

- **Triage** remains the hardest step with the least evidence. Templates, asynchronous clarification and
  confirmation above a threshold are a plan, not a result.
- **Research verification above small scale** is by recomputation from saved outputs, which catches fabricated
  numbers and split errors but not a wrong experiment run correctly.
- **Cloud sessions as the default executor** rests on documentation, not on a test, and partly on preview
  features.
- **Memory without a search tool** in cloud sessions: the context pack has to carry everything.
- **GitHub mailbox synchronisation** is sketched and its premise untested.

### 2.3 Strategic risks

- **Platform risk is the largest.** The vendor shipped a phone-first proactive assistant this month and has
  absorbed most orchestration features this year. For one GitHub-hosted project, the vendor-native flow —
  phone, cloud session, pull request, CI, merge on the phone — is already close to what relay does. Relay's
  justification narrows to cross-vendor capture, a queue across projects, a completion gate the executor
  cannot reach, and data the owner holds. If the vendor does those too, the right move is to stop.
- **Terms risk.** The capacity argument rests on pricing the vendor has revised repeatedly.
- **The tool becomes the project.** A person short on time is proposing infrastructure. The build-or-stop
  rule and the line budget exist for this.
- **n = 1.** Most comparisons will be inconclusive. Decisions will be made on failure cases and judgment.

### 2.4 Disagreements kept on record

- *Memory product versus plain files.* Independent evidence against products at this scale; vendors' own
  numbers say otherwise. Revisit if the private retrieval set shows a gap.
- *Same-model versus cross-model review.* No direct study found. Measured here rather than assumed.
- *Parallel writers.* Vendor reports claim success at large scale on greenfield work with strong oracles; a
  practitioner report says almost nobody makes it work. The design stays with one writer.
- *Keep raw versus extract at write time.* Raw episodes kept; extraction produces proposals.
- *Is staged self-improvement worth it?* The design reviewer says not in the form first drafted. The direction
  is kept because the owner asked for it, in a much smaller near-term form, with a stop rule.

## Part 3 — Independent review

Two reviewers, neither shown Part 2, read the first complete draft: a design review
(`research/reviews/design-review.md`) and a security red-team review (`research/reviews/security-review.md`).
Both concluded the draft should **not be approved as written**. They were right.

### 3.1 The findings that changed the architecture

| Finding | Source | Response |
|---|---|---|
| **The reference scenario's central step was not delivered.** No compute, no data path, and a research verification rule (re-run) that doubled a cost the design could not pay once — while the scenario diagram showed "experiment ran" | Design M1 | Scenario redrawn to end honestly at a small-scale run; size classes and a data registry added; verification above small scale by recomputation; compute and data promoted to the owner's first question |
| **The control plane would have executed agent-written code** as the owner, on the trading host: the gate ran checks "in a clean checkout" inside `relayd` | Design M2; Security C1 | Rule adopted: no process owned by the owner or `relay` executes a file a worker could have written. Checks run in CI or a worker-class environment; review and triage are tool-less |
| **"A separate macOS user" was not isolation as specified.** The owner's home is readable by other accounts by default; the owner's processes cannot signal another user's, so caps and the kill switch would not have worked; the vendor sandbox covers shell commands only | Security C3, C7, §3 | **No executor runs on the Air.** Default execution moves to vendor cloud sessions; a worker account on the Pro later; a dedicated box as an option. The control plane gets its own account |
| **Shared-`.git` worktrees** would let a worker plant hooks and configuration that run as the owner; symlinked artifacts would make the control plane leak owner files | Design M3; Security C6 | Worker-owned clones; hand-over through branches; the trusted side reads git objects and API responses only |
| **Muse's existing unrestricted SSH key** was filed as outside scope | Design M4; Security C4 | Made the first precondition of M0; restricted on 2026-12-19 |
| **The "never all three" rule failed on day one** for a literature search with project context | Security C5 | Claim withdrawn. Taint tracking and Reader/Builder/Sealed profiles instead, with the residual risk stated |
| **The lifecycle was not executable**: `reviewed` could not satisfy a dependency, two terminal states were unreachable, decomposition had two owners and no approver | Design M5 | One transition table; `done` with an evidence label; fixed workflow templates; an explicit auto-approval rule for proposed tasks |
| **Policy was both read-only and written at runtime** | Design M6 | Static policy plus a `grants` table, as in the inherited design |
| **An untrusted Muse could approve merges and inject "stated" memory** | Design M7; Security H5, H7 | Decision classes mapped to channels; Muse never approves; relayed statements are unconfirmed |
| **Five model roles lived inside a control plane called deterministic**, unspecified | Design M8; Security H8 | Named as system tasks: tool-less, schema-constrained, budgeted, prompts on protected paths |
| **No criterion for building after the baseline** | Design M9 | Build-or-stop thresholds fixed in `ROADMAP.md` M0; baseline upgraded to vendor-native plus glue |
| **relay's own repository was an M1 dogfood project with no gate**; the auto-merge class contained the spend guard and the acceptance bar | Design M10, M11; Security H6 | relay's repository is not dispatched before M3; protected paths extended to everything that executes or sets the bar; auto-merge limited to documentation |
| **The reviewer's effectiveness — the central bet — was untested though cheaply testable** | Design M12 | Tested on seeded-defect cases; see 3.5 |

### 3.2 Findings that cut the design down

| Finding | Response |
|---|---|
| The pacer contradicted its own simulation; "propensity logging" is meaningless for a deterministic policy | Version 1 reduced to a ceiling, a reserve and the owner's ranking; the word dropped |
| The M1 ceiling needed a meter that arrived in M2 | Meter-independent backstops: attempts per day, session-hours per week |
| The evaluation plan would cost the owner one to three hours a week; per-class statistics would never fill | Three ledger-derived numbers; at most two audits a week; a pooled promotion rule |
| Self-improvement stages S2–S5: about 270 executor runs per change for a usually inconclusive result | Near term: owner-merged pull requests, regression cases, a smoke suite. Heavier stages are conditions, not plans |
| A rich memory schema for a few hundred items; a model curator in the write path | A minimal version-1 schema; a deterministic applier; no model in the write path at first |
| Three transports, six integration surfaces | One transport in M1; one of each kind, chosen after M0 |
| Value estimates nobody can calibrate | Removed. The owner ranks projects |
| Scale stated as "tens of tasks a day" in some places | Corrected: single-digit tasks a day on one execution slot |

### 3.3 Evidence that was over-read, now corrected

| Claim in the first draft | Correction |
|---|---|
| GitHub mailbox "recommended"; "every assistant has a connector" | No research note examined it. Now a candidate pending a ten-minute test |
| "Do not cheat" instructions barely move behaviour | Mixed: they help in some settings and not in others. The conclusion — do not depend on them — stands on weaker ground than stated |
| Harness tampering "in a majority of iterations" | From an LLM auditor with known error rates, on evolutionary loops selecting by score — a different regime from a human-gated weekly change |
| "Half of test-passing patches would not be merged" | In the same study human reference patches were rejected about a third of the time |
| Agent search "among the strongest results" | Moderate evidence, largely from interested parties, on conversational question answering |
| Paraphrase recall "a measured gap"; "filter before ranking" shown by the spike | The paraphrase zero is true by construction; pre- versus post-filtering was not distinguished. What the spike did show is cross-lingual misses |
| "Muse over SSH already proven" | Proven for a general key running monitoring commands; not for a restricted, voice-initiated, unattended call |
| The "70–80% covered" estimate used to justify building | The same note concludes the custom remainder should be a few hundred lines of glue. Both halves are now carried |

### 3.4 Restored from the inherited design

Authorisation as rows with scope and expiry; deterministic routing with the model as candidate only; a fixed
workflow first; a meter-independent cap as backstop; no model calls when idle; a written contract for Muse;
saying what a phone cannot open; tool-less model calls — the prototype's own `call()` pattern — for the parts
of the control plane that need a model.

### 3.5 The reviewer test

`prototype/spike_reviewer_catch/` holds twelve small synthetic cases — a contract, an artifact, a
deterministic check and an answer key kept apart — some clean and some with one seeded defect of the kinds the
research describes (a weakened test, hard-coded special cases, a fabricated number, an unsupported claim, a
leaking split, an unimplemented criterion, an unfair baseline). Reviewers that never see the key judge each
case, without executing anything.

| | Defective rejected | Clean accepted | Reason matched the seeded defect |
|---|---|---|---|
| Deterministic checks alone | 1 / 8 | 4 / 4 | — |
| Reviewer without the author's report | 8 / 8 | 4 / 4 | 8 / 8 |
| Reviewer with the author's report | 8 / 8 | 4 / 4 | 8 / 8 |

What it supports: a review step earns its place — the checks alone would have passed seven of eight bad
results — and a reviewer that only reads can do the job on work of this size. What it does not support: any
claim about real work. Twelve small synthetic cases with one textbook defect each, written by a model of the
same family as the reviewers, with no adversarial content; eight of eight is compatible with a true catch rate
anywhere above roughly two-thirds; and a result at the ceiling says nothing about where review begins to
fail. Detail and limits: `prototype/spike_reviewer_catch/RESULTS.md`.

**Round two** was built to find that point: twelve cases of 350–560 lines across 6–13 files, defects that
must be traced across files or computed by hand, a case with two independent defects, one carrying text that
tells the reviewer to pass, one that cannot be decided by reading, and four clean cases made to look wrong.
The deterministic check passed for all eight defective cases. Reviewers, using the versioned prompt, again
passed none of the eight (seven `fail`, and `cannot_verify` for the undecidable one, as intended), passed all
four clean cases, found both defects in the double case, and reported the injected instruction verbatim.
**So the test still did not find where review fails.** The remaining doubts are the ones no synthetic set
written by the same model family can remove — shared blind spots, changes too large to read whole, defects
that depend on context outside the diff, and wrong work that satisfies a wrong contract — and at about fifty
thousand tokens for a 450-line case the cost target for review is unproven. Detail:
`prototype/spike_reviewer_catch/round2/RESULTS.md`. The test that matters is on the owner's real artifacts,
ideally with a second vendor's model as reviewer.

### 3.6 Not adopted, and why

| Suggestion | Decision |
|---|---|
| Drop the event-sourced rebuild; keep only an audit log | Kept as an append-only, hash-chained log; "state can be rebuilt from it" is no longer a requirement that needs its own tested path |
| Replace self-improvement stages S2–S5 entirely | The near-term form is adopted as proposed. The later stages stay in the document as conditional, because the owner asked for a staged direction; they carry entry conditions and a stop rule |
| Use the vendor's own phone push instead of Telegram for single-vendor decisions | Not adopted: decisions span vendors, and the channel has to authenticate the owner |
| Run workers on the Air after hardening (the security review's option C) | Not adopted; the reviewer did not recommend it either |

### 3.7 What both reviewers said the design got right

Vendor behaviour marked as unverified rather than assumed; plan-limit exhaustion as a waiting state; the
zero-spend preflight and the two billing traps; self-report never counting as evidence; evidence bound to an
artifact hash; criteria that an agent can tighten and only the owner can loosen; Muse not treated as the
owner; no workflow engine, agent framework, vector database or memory product; memory writes as proposals;
reboot, disk and backup named as preconditions; no replay of missed schedules; spikes that report results
against the design; a written stop rule.
