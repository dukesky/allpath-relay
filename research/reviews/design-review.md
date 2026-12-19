# Design review — allpath-relay (Phase 1 design)

Reviewer: independent principal-engineer review, 2026-12-18.
Scope read: all thirteen files in `docs/` (the ten requested plus `ROADMAP.md`, `CRITICAL_REVIEW.md` and
`DECISIONS.md`, which are referenced by the others), `research/notes/01`–`07` (selectively, to check claims),
the three spike `RESULTS.md` files and `spike_scheduler_sim/results.json`, and the inherited package under
`reference/chatgpt-handoff/allpath-relay/` (`DESIGN.md`, `Muse.md`, `ACCEPTANCE.md`).

Two caveats about this review:

- **The docs moved while I read them.** `ROADMAP.md`, `CRITICAL_REVIEW.md`, `DECISIONS.md`, the two newer
  spike `RESULTS.md` files and a rewritten `RESOURCE_MANAGEMENT.md` §6 appeared mid-review. Findings below are
  against the state on disk at 21:55 PST. `CRITICAL_REVIEW.md` announces a "Part 3" that does not exist yet.
- I ran `prototype/spike_kernel` tests (pass) and read the simulator's raw results. I did not run anything
  against real accounts or the Air.

Citation style: `FILE §section`. Severity: **MUST** (fix before approval), **SHOULD**, **TASTE**.

---

## 0. Verdict

Not approvable as written. The direction (thin ledger around the vendor CLI, native baseline first, evidence
before "done") is defensible. Three things are not:

1. **The reference scenario is not delivered.** Its central step — run a real experiment, compare with a
   baseline, verify independently — has no compute, no data path and a verification rule (re-run it) that
   doubles a cost the design cannot pay once. The docs concede this in three separate places and still draw
   the scenario as if it worked.
2. **The isolation story has a hole in the middle.** Workers run as a separate macOS user, but the
   verification gate — which builds and runs the code the worker just wrote — runs inside `relayd`, as the
   owner, on the host that holds the trading service's credentials.
3. **The documents disagree with each other on states, authority and scope** often enough that two
   implementers would build two different systems. Some of the disagreements make the scenario's own
   dependency chain unexecutable.

The design is also still larger than its own evidence supports: its simulation says most of the pacer does not
matter, its build-versus-buy note says the one real gap, the dispatcher, should be "a few hundred lines", and its statistics
note says most of the planned evaluation will read "not detectable". The roadmap nevertheless plans
6.5–10k lines over roughly six months of a person who has no time.

---

## 1. Does it deliver the reference scenario?

Legend: **D** delivered by the design · **H** hand-waved (plausible, unspecified or unverified) ·
**X** impossible as designed.

| # | Step | Verdict | Why |
|---|---|---|---|
| 1 | Owner speaks the idea to Muse while walking | **H** | Depends on Muse deciding, from a voice turn, to run an SSH/HTTPS call from its VM. That is agent-authored behaviour, not a product feature (`notes/02` §A.5–A.7). The only thing proven is SSH from Muse to the Air in the ops-monitor setup with a general key (`INTEGRATIONS §4`). Not proven: forced-command key, first-connection confirmation, per-fetch approvals with nobody at a screen, capture reliability. The inherited package had a written Muse-side contract (`reference/…/Muse.md`); the new design has none. |
| 2 | Route to the right project | **H** | `ARCHITECTURE §4` says "triage: route to project". No rule for how. The inherited design had one (explicit id → unique registered alias → model *candidate only*; ambiguity → `unfiled`, `DESIGN.md §7`). A wrong route is not just a nuisance: scope is derived from the project (`MEMORY §5.1`), so a misrouted task gets another project's memory. There is no `reroute` or `cancel` verb (`ARCHITECTURE §2`). |
| 3 | Clarifying question "answered now, while present" | **H → X on the Air** | Needs an LLM triage call inside the capture request. The Air allows one agent session at a time (`ARCHITECTURE §6`); if a worker is running, triage either waits (minutes to hours) or breaks the memory rule. At a plan limit it cannot run at all. The promise in `ARCHITECTURE §3` and `ORCHESTRATION §7.3` ("front-load") is not backed by a mechanism. |
| 4 | Pull project memory | **D, conditional** | Works once the vault has content. Vault is not in M1 ("a per-project notes file", `ROADMAP M1`). No bootstrap: nothing says how the project's existing knowledge (repo, instruction files, old chats, the "approved 30-day baseline" of the inherited scenario) gets in. |
| 5 | Turn the idea into a verifiable contract | **H** | One paragraph (`ARCHITECTURE §3`). `CRITICAL_REVIEW §2.3` calls it "the hardest step … with the least design" and leaves it there. Every downstream guarantee (ratchet, stop rule, "good enough is defined before work starts", `ORCHESTRATION §4`) rests on criteria a model invented and nobody approved. |
| 6 | Decompose: literature ∥ plan → run → analysis | **X as written** | (a) Who decomposes is contradictory (§2, C1). (b) Child tasks enter as `proposed` and need "a policy rule or the owner" (`ORCHESTRATION §3`) — the rule is unspecified, so the owner is back in the loop. (c) A plan task ends in `reviewed`, not `verified` (`ORCHESTRATION §5.2`), and a task is ready "only when every upstream is `verified`" (`ORCHESTRATION §3`). The run can never start. |
| 7 | Literature research | **D** | Headless Claude Code with web access. Writing profile exists. |
| 8 | Experiment design | **D** | Produces a reviewed plan — exactly what the inherited 0.3 design delivered. |
| 9 | Implement | **H** | Fine in principle; the repository mechanics are not (worktree versus separate user, §2 C10; where the canonical repo lives; how a branch reaches the owner's Pro). |
| 10 | **Run experiments on authorised data** | **X** | No compute: the Air cannot train (`ARCHITECTURE §6`); the Pro is "when awake" with no spec for user, sandbox, wake policy or data location, and is out of M1 (`ROADMAP M1`); cloud sessions have no GPU and only reach repos on GitHub; a GPU is "a spend decision" against a $0 constraint. No data: no document says what "authorised data" is, where it lives, how big it is, or how a worker user with "no access to the owner's home" and restricted egress reads it. The scenario's teacher is "the production model"; if that is an employer artefact it is excluded by construction (`VISION` non-goals) and nobody asked. |
| 11 | Compare with baseline | **X** (follows 10) | The research profile also wants the baseline "under the same budget and split" (`ORCHESTRATION §5.2`) — a second training run. |
| 12 | Independent verification | **Partly X** | E1 is delivered but runs agent code as the owner (§2 C9). E2 "re-run reproduces within tolerance" is required for research (`ORCHESTRATION §5.2`) and doubles step 10; `CRITICAL_REVIEW §2.3` admits it. E3 (fresh-context reviewer) is delivered; its real catch rate is unknown. |
| 13 | Iterate | **D** | Bounded attempts, fingerprint stop; tested in the kernel spike. |
| 14 | Update memory | **H** | The curator is an LLM job described by responsibilities only (`CRITICAL_REVIEW §2.3`). The spike says the hard part is exactly what the curator must do: produce correct scope labels and supersession links at write time (`spike_memory_retrieval/RESULTS.md §6`, "Imperfect metadata"). |
| 15 | Report back concisely | **D via Telegram, H via Muse** | Telegram digest is a documented API and is in M1. The Muse path depends on an unattended scheduled poll nobody has seen work (`notes/02` §E.5) and passes the digest through Muse's own summarisation, which can blur "verified / reviewed / not done" — the distinction the digest exists to protect. Each line carries "one reference" (`ORCHESTRATION §8`) that nothing on a phone can open: there is no dashboard (`ARCHITECTURE §10`) and artifacts live on the Air. |
| 16 | Decision queue; other work continues | **D** | The best-supported part; kernel invariant I2. Which channel may answer which kind of question is not settled (§2 C8). |

**Summary.** Capture, plan, code, queue and Telegram digest are delivered or close. The part that makes the
scenario a *research* scenario (steps 10–12) is not. `ARCHITECTURE §4` shows a final digest reading
"experiment ran, +x on metric with CI" and then says, one line below the diagram, that running experiments is
"not promised". `ROADMAP M1` calls itself "the smallest system that runs the reference scenario" while
shipping only software and plan profiles (the research profile is M2) and listing "ML experiments beyond toy
scale" as blocked on "a compute decision by the owner". The compute question is the fifth owner question's
afterthought (`DECISIONS H5`: "Also: is there a budget…"). It should be the first.

What M1 can honestly deliver for this scenario is: *"plan reviewed; code written and tested; toy-scale run on
public data; real experiment not run."* That is the inherited design's stated outcome plus code execution.

---

## 2. Contradictions across documents

| # | Statement A | Statement B | Consequence |
|---|---|---|---|
| C1 | `ARCHITECTURE §4`: `relayd` decomposes ("R→R: decompose") before any worker is leased | `ORCHESTRATION §1`: decompose is in the executor's inner loop, "we do not model or reimplement it"; `ORCHESTRATION §3` / `DECISIONS D4`: children enter as `proposed` | Nobody owns decomposition; the approval path for `proposed` is undefined. |
| C2 | `ORCHESTRATION §5.2`: plan/design text ends in state `reviewed` | `ORCHESTRATION §2` state diagram has no `reviewed`; `§3`: ready only when upstream is `verified` | A plan can never unblock the work it plans. |
| C3 | `ORCHESTRATION §2` lists terminals `failed`, `cancelled` | No transition leads to either; "budget spent" goes to the decision queue (`§4`); a decision that expires is "dropped" (`§7.2`) with no task state | The lifecycle is not a state machine yet. The kernel spike has a legal-transition table (`relay_kernel/model.py`); the doc does not match it by construction. |
| C4 | `ORCHESTRATION §1`: outer loop is "deterministic code"; `ARCHITECTURE §2`: dispatcher makes no "model calls of its own" | Triage drafts contracts (`ARCHITECTURE §3`), curator consolidates memory and labels failures (`§2`), weekly diagnosis clusters failures (`SELF_IMPROVEMENT §2.2`), "API-credit pool for … triage, curation, reviews" (`RESOURCE_MANAGEMENT §5`) | There are at least five LLM roles inside the "deterministic" control plane with no user, sandbox, tools, budget, prompt owner or check on their output. |
| C5 | `ARCHITECTURE §2`: policy is "human-owned files … loaded read-only by `relayd`"; `SELF_IMPROVEMENT §3`: "not writable by any agent" | Maximize is "stored as a temporary policy entry" (`RESOURCE_MANAGEMENT §5`); accepted precedents "become policy entries" (`ORCHESTRATION §7.3`); autonomy level is "a setting in policy" changed on approval (`§7.4`); "demotion is automatic" (`SELF_IMPROVEMENT §6`) | Either `relayd` writes policy (then the Telegram handler is a policy-write path) or the owner hand-edits files over SSH (then it is not phone-first). |
| C6 | `ARCHITECTURE §2`: "seven verbs" | `INTEGRATIONS §4` uses `projects`; `§8` lists `decisions.list` and omits `digest`/`ack`/`resolve`; `SECURITY §4.5` adds `pause`; nothing provides cancel, reroute, reprioritise or approve-proposed | The interface is not defined. |
| C7 | "Tens of tasks a day" (`ARCHITECTURE §7, §9`; `ORCHESTRATION §3`; `DECISIONS D3`) | "Tens of tasks a week" (`MEMORY §5.4`; `EVALUATION §6`); one session at a time on the Air (`ARCHITECTURE §6`) | With worker + checks + reviewer + up to two revisions per task, one serial session yields single-digit tasks a day at best. Every sample-size argument should use the lower number. |
| C8 | `INTEGRATIONS §4`: Muse may resolve "R0–R2 questions" | `ORCHESTRATION §7.1`: R0/R1 are "agent decides" (no question exists), R2 includes "merge to a project's main branch"; `SECURITY §4.1` restricts only R3 | A prompt-injected Muse can approve merges. And tiers classify *actions*; most queue items are direction choices, approvals of proposed work, grants (a mode change is "a grant of authority", `RESOURCE_MANAGEMENT §5`) and memory confirmations, which have no tier. |
| C9 | `SECURITY §4.2`: workers are an unprivileged user with no access to the owner's home or the trading service | `ARCHITECTURE §2`: the gate "runs deterministic checks itself in a clean checkout"; `ORCHESTRATION §5.1`: E1/E2 "produced by `relayd`"; `ARCHITECTURE §6`: `relayd` runs as `owner` | Tests, build scripts and experiment code written by the agent execute as the owner. `ARCHITECTURE §6` also labels the trading service "different user context"; per the host's own setup it is a user LaunchAgent of the same account `relayd` uses. |
| C10 | Attempt = "its own git worktree" created by the dispatcher (`ARCHITECTURE §2, §3`) | Worker has "no access to the owner's home" (`SECURITY §4.2`) | A worktree shares the parent repository's `.git` (objects, refs, config, hooks). To commit, the worker must write there; then it can plant hooks or config the owner's next `git` command runs. Git's ownership check will also refuse cross-user repositories unless overridden. |
| C11 | `ROADMAP M1`: "not in M1: any self-modification" | `ROADMAP M1`: dogfood project is "relay's own repository"; `ORCHESTRATION §5.2` requires E4 for changes to relay; `SELF_IMPROVEMENT §6` S3 requires the evaluation environment | M1 has an agent changing relay under the ordinary software profile — S3 without its gate. |
| C12 | `RESOURCE_MANAGEMENT §6` ("Consequences for v1"): protection level and hard ceiling first; order by priority and age; add value density "only then" | `RESOURCE_MANAGEMENT §5` ("Version 1") specifies the full score, pacing curve, floor and cascade; `ROADMAP M2` and `DECISIONS D18` ship pacing curve, value floor, three modes and propensity logging | The doc contradicts its own experiment. |
| C13 | `ROADMAP M1`: "a fixed weekly ceiling on background share" | Usage meter is M2 (`ROADMAP M2`); freshness of headless usage signals is unverified (`RESOURCE_MANAGEMENT §3`) | A *share* cannot be enforced without the meter. |
| C14 | `EVALUATION §2.1`: baseline logged "through the same ledger" before relay runs | `ROADMAP M0`: "no relay code … logging by hand" | The baseline either needs the system it is a baseline for, or is a diary kept by a man with no time. |
| C15 | `SELF_IMPROVEMENT §6` S4 auto-merges "prompts, adapters" as low-risk | The adapter's preflight *is* the zero-spend guard (`INTEGRATIONS §3`; `RESOURCE_MANAGEMENT §2`); the reviewer and triage prompts *are* the acceptance bar, while only "profile minimums" are protected (`SELF_IMPROVEMENT §3`) | The auto-merge class contains the two things the boundary exists to protect. |
| C16 | `MEMORY §4.3`: an owner's explicit statement is `stated`, "active immediately" | Muse is the default voice channel and is "not trusted as the owner" (`INTEGRATIONS §4, §9`; `SECURITY §2`) | The main way the owner speaks is the channel that cannot authenticate him. Either Muse-relayed statements are trusted (poisoning path into precedents) or they are not (and "learns my preferences" needs a second confirmation step nobody designed). |
| C17 | `EVALUATION §9.4`: canary = new version handles "a slice" of tasks, compared with the incumbent | `SELF_IMPROVEMENT §2.6`: drain → switch → canary; `ARCHITECTURE §2`: one writer to one SQLite file | No slice is possible. The canary is a before/after with a handful of tasks; "automatic rollback on guardrail breach" will fire on noise or never. |
| C18 | `ARCHITECTURE §2`: verification profiles and minimums live in human-owned policy | `MEMORY §2`: verification profiles are procedural memory in the vault; `MEMORY §6`: owner feedback becomes "a line in a verification profile" | Which copy is canonical, and may the curator write it? |
| C19 | `ARCHITECTURE §6` diagram: Muse VM is a "tagged node, relay port only" | `INTEGRATIONS §4`, `SECURITY §4.1`: joins untagged as the owner; tag reported lost on re-authentication | The diagram shows a control that does not hold. |
| C20 | `EVALUATION §7`: attention minutes from "dwell time … (dashboard…)"; `ROADMAP` risk table: "everything else is logged automatically" | `ARCHITECTURE §10`: no dashboard; Muse exposes no telemetry; Telegram cannot measure dwell | The denominator of the north-star metric is a weekly guess. |
| C21 | `INTEGRATIONS §3`: worker reports through relay's MCP server | `CRITICAL_REVIEW §2.2`, `ROADMAP M1`: M1 has CLI and HTTP only; `INTEGRATIONS §3` also asks for a JSON-schema result manifest on stdout | Two reporting paths, neither chosen. |
| C22 | Evidence ladder E0–E5 (`ORCHESTRATION §5.1`) | "E1–E4" (`EVALUATION §3`); failures labelled "at the time they occur" (`EVALUATION §4`) versus by the off-peak curator (`ARCHITECTURE §2`) | Minor; fix when editing. |

---

## 3. Load-bearing, unverified assumptions (ranked by damage if false)

`CRITICAL_REVIEW §2.1` lists seven. It omits the two that hurt most (2 and 4) and under-tests two others
(5 and 6).

| Rank | Assumption | If false | Cheapest test |
|---|---|---|---|
| 1 | Unattended `claude -p` on the plan login stays permitted, practical and the default path. (`--bare`, which cannot use the plan login, is slated to become the headless default; the June change is paused "for now"; nothing defines "ordinary, individual usage"; a request *originated by another vendor's assistant* is an unaddressed case — `notes/01` §2.4.) | The economic premise goes. The fallback pool is $200/month of API credits at API rates — by inference a small fraction of what the plan allows; nobody has priced a typical task against it. | Cannot be tested, only asked. Write to the vendor through the contact route on the legal page (`notes/01` §2.4, `notes/06` §11.1) before M1, not "optionally" (`DECISIONS H3`). One email. |
| 2 | Compute and data exist for the owner's real experiments | The headline scenario is never delivered at any milestone | One hour, no code: write down the actual experiment — dataset, size, model, teacher source, expected wall-clock on the Pro. Run the baseline once by hand. |
| 3 | A separate macOS user works under `launchd` with a script token, can be started, monitored and killed by `relayd`, can do git work without touching the owner's repositories, and fits beside the trading service | Workers leave the Air; "always-on execution" is gone (`DECISIONS D16` option b) | Half a day (`INTEGRATIONS §11` test 1) — but extend it to a real repository task including commit, hand-back and a clean-checkout test run under a *third* identity. |
| 4 | The M1 line count (2–3k) and the "thin" label | Maintenance becomes the project. The kernel spike is ~770 code lines for the state machine alone, with no gateway, adapter, stream parser, gate, Telegram bot, triage or backup. | Write a module list with line budgets before M1; stop if M1 exceeds 4k. |
| 5 | A fresh-context same-model reviewer catches false "done" at a useful rate, cheaply. (`notes/05` §6.1: verifier agents show "early victory"; "not a silver bullet"; LLM judges were weak false-success detectors.) | The gate is ceremony and autonomy is granted on it | Half a day, before M1: take 10 past artifacts, seed known defects (weakened test, fabricated number, unsupported claim, off-by-one split), measure catch rate and tokens. `CRITICAL_REVIEW §2.1` says "only … weeks will tell"; that is not true. |
| 6 | Triage can turn spoken ideas into contracts the owner would sign | Confidently verified wrong work | One hour: 20 real past ideas through a draft triage prompt; owner marks each contract usable / wrong / vague. |
| 7 | Muse can submit and poll unattended, and capture is reliable by voice | Default entry point becomes Telegram or a Shortcut | One afternoon (`INTEGRATIONS §11` test 3), plus 20 spoken captures on an actual walk: count filed, lost, misrouted. |
| 8 | The owner will rate five artifacts a week, properly, for months | Every quality number and the whole autonomy ladder lose their basis | Two weeks during M0. Time it. A real audit of a research result is not "one tap". |
| 9 | Usage signals are available and fresh headless; one serial session can consume a meaningful share of an Ultra week at all | Pacing has nothing to pace; the "unused 80–90%" stays unused for a different reason (one slot) | Three representative runs; read utilisation deltas. |
| 10 | An LLM curator maintains scope labels and supersession links well enough for "staleness: target 0" (`EVALUATION §5`) | Stale facts are served with full confidence, exactly as in the spike's unfiltered runs | Re-run the retrieval spike with 10–20% of links and labels removed. |
| 11 | The Air recovers from a reboot; disk has room for clones, transcripts, artifacts | Silent outage; trading service at risk from a full disk | `INTEGRATIONS §11` test 7. Already planned. |
| 12 | ChatGPT's GitHub connector can create issues in a private repository | Hand-off is email or paste | Ten minutes. Note that no research note studied this (§6). |

---

## 4. Over-engineered, and missing

### 4.1 Delete or shrink

The roadmap already keeps the vault, pacing, GitHub and self-modification out of M1. That is right. What
remains over-built:

| Item | Where | Why it can go | Replace with |
|---|---|---|---|
| Value-density score, pacing curve, three modes, model cascade | `RESOURCE_MANAGEMENT §5`; `ROADMAP M2`; `DECISIONS D18` | The design's own simulation: ranking "barely matters"; the burn curve "adds no value (2833 vs 2830)" and costs 4.6 h of cycle time; aging has no effect; the floor *lowers* realised value (`spike_scheduler_sim/RESULTS.md` S7). The simulator also assumes three slots and a rolling five-hour window; the deployment has one slot and, on a verified Ultra account, no such window. | A hard weekly background ceiling, a fixed reserve, projects in owner-ranked order, oldest first. One screen of code. Revisit when the backlog exceeds capacity for a month. |
| Propensity logging "from day one" | `RESOURCE_MANAGEMENT §5, §7`; `DECISIONS D18` | The policy is a deterministic argmax. Its propensities are 0 or 1; off-policy estimation needs randomisation the design never introduces. At single-digit dispatches a day there is nothing to estimate anyway. | Log the candidates and the choice. Drop the word. |
| Earned autonomy from per-class Wilson intervals | `ORCHESTRATION §7.4`; `EVALUATION §3` | Cells are (project, task type, verifier version). With zero rejections, showing a false-done rate under 10% takes about 35 audits *in one cell*; at five audits a week spread over cells, that is most of a year, reset on every reviewer-prompt change. | Pooled rule per project: *N* consecutive accepted audits promotes, any rejection demotes. State the starting level (the docs never do). |
| Golden suite with dev/held-out split, paired fresh runs, A/A, canary, ratchets | `SELF_IMPROVEMENT §2.5, §5`; `EVALUATION §8–9`; `ROADMAP M3` | 30 tasks × 3 arms (old, old, new) × 3 trials = 270 agent runs per change; at roughly an hour each on one serial session that is eleven days of the Air per change. `notes/07` §4.3 says 30 tasks detect only 20–25-point effects; the design agrees most results will read "not detectable" (`SELF_IMPROVEMENT §5`). A procedure whose usual output is known in advance is ceremony. | See §8. |
| Stages S3–S5 specified in detail | `SELF_IMPROVEMENT §6` | Provisional by the design's own account (`CRITICAL_REVIEW §2.2`); source of C15 | One paragraph: "not before M3 evidence". |
| Bi-temporal fields, confidence floats, `review_after`, conflict table, retraction propagation, hard deletion, leakage canaries, impression logs | `MEMORY §3–5` | "A few hundred items in its first months" (`CRITICAL_REVIEW §2.2`). Each field implies behaviour. | Vault v1: one file per item; scope by directory; `source`; `supersedes`; `status`. Everything else when a failure asks for it. |
| LLM curator as a component | `ARCHITECTURE §2`; `MEMORY §4.4` | Write-time extraction is where errors enter, by the design's own evidence (`MEMORY §1`) | Proposals land in a queue; verified-task outcomes are appended mechanically; the weekly packet is the curator until volume forces otherwise. |
| Three transports | `ARCHITECTURE §2`; `DECISIONS D12` | Muse reaches the Air by SSH today; Telegram is outbound | M1: CLI (local and SSH). HTTP when a client needs it. |
| Event-sourced rebuild of state | `ARCHITECTURE §2` | An append-only audit log is useful; a tested replay path is extra code for a single-node SQLite with nightly backups | Keep the log; drop "state can be rebuilt" as a requirement. **TASTE.** |
| Standing generators | `RESOURCE_MANAGEMENT §5` | Machine-generated work is the make-work the design says it forbids, behind a floor nobody can calibrate | Remove until the owner's backlog is empty. |
| GitHub mailbox, email-in, ntfy, Codex reviewer, cloud sessions, Pro worker | `ARCHITECTURE §8`; `INTEGRATIONS` | Six integration surfaces for one user | One of each kind, chosen after M0. |
| Nine-label failure taxonomy applied automatically | `EVALUATION §4` | Needs yet another LLM labeller; feeds a loop that should not be built yet | Three labels a script can assign: environment, limit, verification-failed. |

### 4.2 Missing or under-specified

| # | Gap | Where it should be | Concrete fix |
|---|---|---|---|
| G1 | **Vague idea → verifiable contract** | `ARCHITECTURE §3` | Contract templates per work type. Triage runs asynchronously: capture returns an id immediately; the clarifying question arrives on Telegram within minutes. For any task above a budget threshold the owner confirms the contract in one line before dispatch. Define "exploratory" tasks whose success is "the experiment was run correctly and the conclusion follows", not "the hypothesis held". |
| G2 | **How research tasks get data and compute** | nowhere | A data registry in policy (name, location, size, licence, allowed domains, allowed hosts). Experiment size classes: S (minutes on the Air), M (Pro), L (rented — a decision). Verification by class: S re-run; M/L recompute metrics from saved predictions and checkpoints, check splits and seeds, re-run a subsample — never a second full training. |
| G3 | **System-LLM roles** (triage, reviewer, curator, labeller, diagnoser) | `ARCHITECTURE §2` | Model them as system tasks in the ledger: own profile, no tools, no network, fixed budget, versioned prompts, sampled in the weekly audit. Say which pool and which OS user. |
| G4 | **Cost of verification** | `ORCHESTRATION §4` says "one short run" | Per verified task the system spends: triage + worker + clean-checkout checks + reviewer, plus up to two revisions each re-checked and re-reviewed, plus curation. `notes/05` §5.1 puts multi-agent overhead at 3–10×. Set a target (for example verification ≤ 30% of task tokens), measure it in M1, report it in the digest. |
| G5 | **Value estimates** | `RESOURCE_MANAGEMENT §5` | Stop estimating value. The owner ranks projects once; tasks inherit rank. The "value floor" becomes "the owner or an accepted contract asked for this". Remove value weighting from the north-star metric (§7). |
| G6 | **Correcting a wrong route; cancelling; reprioritising** | `ARCHITECTURE §2` | Add `reroute`, `cancel`, `reprioritise`. A reroute after dispatch is a scope incident: abandon the attempt, list what context the wrong project's pack exposed. Deterministic routing first, model as candidate only. |
| G7 | **Interactive sessions the owner starts himself** | `CRITICAL_REVIEW §2.3` names it, no fix | Claude Code session hooks on his own machines that register start/stop with the ledger and offer a memory proposal at the end; relay's `memory.search` available to those sessions; a `relay adopt` command to turn a hand-started session into an attempt. Otherwise the tool he uses most stays a silo and "stall time" cannot be measured. |
| G8 | **Repository topology** | nowhere | Where the canonical repository of each project lives; workers use their own clone under their own home and hand back a branch by fetch into a quarantine bare repository; `relayd` never runs `git` with hooks or foreign config in a worker-writable directory; how the branch reaches the Pro; per-repository lock shared with the owner's interactive work. |
| G9 | **Launching a worker as another user** | `INTEGRATIONS §3` ("launched as the worker user") | `relayd` is a user LaunchAgent; it cannot start a process as another user without `sudo` rules or a LaunchDaemon. Simplest: the worker user runs its own small pull-loop (a LaunchDaemon with `UserName`) that leases over the gateway — the same model already planned for the Pro. Then the dispatcher is not a parent process and the kill path must be specified. |
| G10 | **Authority store** | `ARCHITECTURE §2` | Static policy file (ceilings, protected paths, principals), hand-edited. Dynamic grants in a ledger table (principal, project, action, data class, expiry, revoked) created only from the owner's authenticated channel and bounded by the static ceilings. This is the inherited `grants` table (`DESIGN.md §5`), which was right. |
| G11 | **Decision classes and channels** | `ORCHESTRATION §7` | Table: direction choice / routing / approve proposed work / grant or mode change / memory confirmation / audit → which principals may answer. Muse-relayed owner statements enter as `stated, unconfirmed` and cannot create a precedent or grant until confirmed on Telegram. |
| G12 | **Digest recipient and evidence link** | `ORCHESTRATION §8` | Telegram is the authoritative digest (buttons for audits and decisions). Muse may narrate it, marked non-authoritative. Each line's reference is either inline text or a tailnet-only static page; say which, and say what the owner sees with VPN off. |
| G13 | **Muse-side contract** | `INTEGRATIONS §4` | A one-page instruction for Muse, as the inherited `Muse.md` was: when to file, what to say back, never to claim more than "filed", what to do when the call fails. |
| G14 | **Login expiry** | `RESOURCE_MANAGEMENT §3` | The meter and any cloud or phone feature need the full login, which "expires, not extended by use" (`INTEGRATIONS §3`). Alert at the documented 10-day warning; define behaviour when it lapses. |
| G15 | **CLI drift** | `INTEGRATIONS §3` (preflight only) | Pin the CLI version on the worker. An upgrade is a change: run a five-task smoke suite, then move the pin. This is the most valuable piece of "self-maintenance" and it is absent. |
| G16 | **Protecting the trading service from load, not just memory** | `ARCHITECTURE §6` | A fanless M1 Air under sustained CPU throttles everything. Run workers at background QoS; define a latency or health signal from the trading service that pauses dispatch. |
| G17 | **Telegram bot identity** | `INTEGRATIONS §2` | The host's operating rules imply the trading agent already runs a Telegram poller. Relay needs its own bot and token; two pollers on one token conflict. |
| G18 | **Vault bootstrap and bilingual keys** | `MEMORY §4`; `ROADMAP M2` | A one-off import per project from the repository and instruction files. Store English and Chinese keywords on every item at write time: the spike already shows cross-lingual misses (`RESULTS.md §5`, cases q12, q51, q53), and `SELF_IMPROVEMENT §7` stages a three-week "discovery" of this known fix as its worked example. |
| G19 | **Network egress control** | `SECURITY §4.2` | "Egress limited to the model provider" has no mechanism on macOS in this design; the vendor sandbox covers shell commands only. Name the mechanism or delete the claim. The two-of-three rule is applied only to *restricted* scopes; ordinary private project context plus web plus egress is all three. Say so in `SECURITY §6`. |
| G20 | **Build-or-stop rule** | `ROADMAP M0` | See §5. |

---

## 5. Is the thin control plane the right answer?

### (a) Strongest case for vendor-native features plus conventions

`notes/06` §9 estimates ~85% of backlog-to-execution is covered natively and says the custom remainder should
be "a few hundred lines, one config file", with "a reviewed pull request per week" as sufficient
self-improvement and autonomous self-evolution listed under over-engineering. Concretely, **A0+**:

- Capture: Muse over SSH appends to a backlog file in a git repository (the one transport already working).
- Execution: Claude Code background sessions or Remote Control server mode on the Air; `/goal` loops;
  worktrees. Interactive sessions wait and auto-continue at a plan limit; headless runs fail
  (`notes/01` §3.3) — so part of the design's `waiting_capacity` handling may come free (whether background
  sessions behave the same way is untested).
- Evidence gate: a Stop hook that runs the project's checks and a clean-context review prompt, and refuses to
  stop otherwise. Hooks are deterministic enforcement points (`notes/01` §5).
- Pacing: a 50-line script reading the documented rate-limit fields, refusing to start background sessions
  above a ceiling.
- Decisions and results: native phone push ("when a decision is needed"); one scheduled prompt writes a daily
  digest across backlog files.
- Memory: a vault repository imported by instruction files; full-text search when needed.

What A0+ lacks: an evidence gate *outside* the executor's reach, one queue across projects, enforced
per-principal scopes, and anything for a second vendor. Those are real. They are also much smaller than an
event-sourced ledger with leases, fencing and a gateway.

**Do the docs answer it?** Partly. `ARCHITECTURE §7` A0 argues against a version of the native option with no
scripts at all, then concedes "run it first". `ROADMAP M0` runs that bare version for one to two weeks with a
hand-kept diary and exits on "a written list of what the native setup lacked". There is no threshold. Every
alternative lacks something; a list will always exist; M1 will always follow. `EVALUATION §2` demands that the
metric and threshold be fixed before a comparison is run — the rule is not applied to the largest decision in
the project.

**Required:** make the baseline A0+, and pre-register the numbers that justify M1 — for example: "build M1
only if, in two weeks of A0+, (i) at least three tasks stalled more than 48 h waiting on something a ledger
would have unblocked, or (ii) at least two results were marked done and were not, or (iii) capture from Muse
failed more than once in ten."

### (b) Strongest case for the inherited design

It never puts agent-written code on the trading host. Its executor has no tools, so a prompt injection can
produce a bad essay and nothing else. Its outcome for the reference scenario — "plan reviewed, experiment not
run" — is exactly what the new M1 can honestly claim. It ships an offline demo and an acceptance matrix with
real-device honesty ("passes only if the receipt is seen on the phone", `ACCEPTANCE.md` T14). Its call cap
needs no meter. Its authorisation is data with an expiry.

**Do the docs answer it?** Yes on the main point, fairly: `CRITICAL_REVIEW §1` is right that a text relay does
not remove the owner from the loop, that the file inbox manufactures its own security problems, and that the
sequencing put the valuable part last. I agree the inherited design should not be built.

### What the new design discards that was right

| Inherited position | Where | Status in new design |
|---|---|---|
| Authorisation as rows with scope, expiry and revocation | `DESIGN.md §5` `grants` | Replaced by "read-only policy files", which then cannot hold the runtime grants the design needs (C5). **Restore.** |
| Routing: explicit id, then unique alias, model proposes only; corrections update aliases without widening visibility | `DESIGN.md §7` | Reduced to "triage routes". **Restore.** |
| A fixed research workflow first; general graph later | `DESIGN.md §8` | M1 builds general dependencies and model-driven decomposition at once. **Restore** — it also removes C1 and C2 for M1. |
| A meter-independent cap on calls | `DESIGN.md §9` | Dismissed as "a cap on the wrong quantity" (`CRITICAL_REVIEW §1.2`). As the *only* control, yes. As the backstop when the meter is wrong or absent (C13), it is the right quantity. **Restore** as attempts per day and session-hours per week. |
| An idle scheduler makes no model calls; `doctor` never spends quota | `DESIGN.md §8, §12` | Standing generators, curator runs, and a meter that sends a usage prompt of unknown cost (`RESOURCE_MANAGEMENT §3`). **Restore the rule.** |
| A written contract for Muse | `Muse.md` | Absent (G13). |
| Saying plainly what a phone cannot open | `DESIGN.md §6` | Absent (G12). |
| "Reviewed" is not "verified" | `DESIGN.md §8` | Kept in prose, lost in the state machine (C2). |

---

## 6. Where the docs claim more than the notes support

| # | Claim in docs | What the notes say | Severity |
|---|---|---|---|
| E1 | GitHub mailbox is "recommended"; "every assistant already has an official GitHub connector" (`ARCHITECTURE §7` A5, `§8`; `DECISIONS D14`) | No note examines any assistant's GitHub connector for issue creation or private-repository writes. `notes/02` mentions GitHub only as an event source for ChatGPT tasks and as a Muse connector "named in press". The recommendation is the author's idea carrying a `[to verify]` tag. | SHOULD — demote to "candidate" until the ten-minute test. |
| E2 | Coverage is "70–80%", so build A1 (`ARCHITECTURE §1`; `RESEARCH §2`) | The same note's conclusion is a glue layer of "a few hundred lines", self-changes "only through pull requests the human merges", and a list of over-engineering that includes autonomous self-evolution (`notes/06` §9.2–9.3). The number was carried over; the conclusion was not. | SHOULD |
| E3 | "'Do not cheat' instructions barely move behaviour" (`SECURITY §3`; `SELF_IMPROVEMENT §1`) | Mixed. One task stayed at 80% under such a prompt; an "intended methods" prompt was followed 95% of the time (`notes/07` §3.1); a strict prompt is reported to take one model from 92% to 1% on one benchmark (`notes/05` §6.1), and environment hardening removed 87.7% of exploits. The headline 30.4% is on a research-engineering benchmark; the same evaluator measured **0.7%** on a general task suite. The conclusion (enforce in the OS) stands; the premise is overstated, and the control stack is sized for the 30% world. | SHOULD |
| E4 | Harness tampering "in a majority of iterations" (`SELF_IMPROVEMENT §1`) | Figures come from an LLM auditor with 74.9% recall and a 6.3% false-positive rate, on evolutionary loops that select by benchmark score (`notes/07` §2.2). A human-gated, one-change-a-week system is a different regime. The docs carry "as reported" but not the regime difference. | SHOULD |
| E5 | "Roughly half of test-passing patches would not be merged" (`RESEARCH §3`; `ORCHESTRATION §5.3`) | Same study: human reference patches were merged only about 68% of the time; one attempt, no CI, three repositories (`notes/05` §6.1). "Half not merged" has to be read against a human baseline where a third were not merged either. | SHOULD |
| E6 | Multi-agent "error amplification in independent-agent topologies" tagged confirmed (`RESEARCH §3`) | The paper's own regression finds the amplification effect not significant (p = 0.658) (`notes/05` §5.1). | TASTE |
| E7 | "Iterative search by the agent is among the strongest results in the research" (`MEMORY §5.3`); lexical first, dense deferred (`MEMORY §1, §5.2`) | `notes/04` §3.4 rates it "moderate, all from interested parties"; the grep study's authors disclaim generality and vector search won half the pairs under a different tool format; the note's own inference is "hybrid is best, differences are small". All of it is conversational question answering, not retrieval of typed claims for task context. | SHOULD |
| E8 | Paraphrase recall is a "measured gap" (`ARCHITECTURE §10`; `MEMORY §9`; `DECISIONS D9`); "filter before ranking" as a spike consequence (`RESEARCH §3`) | The spike calls paraphrase recall of zero "tautological — true by construction", says pre- versus post-filtering was "not shown", that the re-score weights are "untested, not validated", and that leak rates are inflated by planted collisions (`RESULTS.md §6–7`). What it did show — cross-lingual misses in ordinary queries — is the finding the docs play down. | SHOULD |
| E9 | "Muse-over-SSH already proven in the owner's setup" (`ARCHITECTURE §8`) | Proven: an agent host with a general key running monitoring commands. Not proven: voice-initiated, forced-command, scheduled and unattended (`notes/02` §E.4–E.5). | SHOULD |
| E10 | Reviewer as the standing gate, "one short run" (`ORCHESTRATION §4`) | `notes/05`: verification agents pass work without testing ("early victory"); verification failures are ~23% of observed multi-agent failures; judges were poor at detecting false success. The docs list reviewer quality as an assumption but cost it as solved. | MUST (via assumption 5) |
| E11 | Simulation supports "pacing with a shrinking protection level" (`RESOURCE_MANAGEMENT §4–5`) | §6 of the same document now reports the negative results honestly. The rest of the document, the roadmap and D18 do not follow them (C12). | SHOULD |

Fairly represented, for the record: the subscription-terms risk, the billing traps, MCP's limits, the
no-memory-API finding, the workflow-engine argument, and the novelty assessment.

---

## 7. Can one busy person actually measure this?

No, not as specified. Count what `EVALUATION` and its neighbours ask of the owner every week:

- five audits (`§3`) — each requires opening and judging an artifact; for a research result that is 10–30
  minutes, not a tap;
- a sample of extracted memories to accept, edit or reject (`§5`);
- epistemic-label agreement checks (`§5`);
- inferred preferences to confirm and precedents to promote (`MEMORY §6`; `ORCHESTRATION §7.3`);
- occasional review of things the verifier *rejected* (`§3`);
- the failure-cluster report (`SELF_IMPROVEMENT §2.2`), a ration of improvement proposals (`§2.3`);
- a self-reported minutes figure (`§7`);
- plus the decisions themselves.

Plausibly one to three hours a week of meta-work, for a system whose purpose is to return hours. The design
cites a human-gated system whose human load per task *rose* (`SELF_IMPROVEMENT §1`), then builds the same
shape.

Specific metrics that will not work:

| Metric | Problem |
|---|---|
| VOAH (north star, `§1`) | Numerator is "value-weighted" by weights the system or owner assigns and rises with finer decomposition; denominator is a weekly guess (C20). It cannot show a trend. |
| Stall time baseline (`§2.1`) | Needs either the ledger or a diary (C14). |
| Switchback by project-week (`§2.3`) | Requires the owner to run designated projects by hand on schedule. He will not. |
| False-done rate per (project, type, verifier version) (`§3`) | About 35 clean audits per cell to bound it under 10%; cells will never fill. |
| Autonomy ratio (`§4`) | Rises when the system adds verification steps. |
| Repeat-correction rate (`§1, §5`) | Someone has to recognise and label a correction as a repeat. |
| Attention minutes (`§7`) | No surface in the MVP can observe dwell. |

**Fix (SHOULD).** Three numbers, all derivable from ledger events with no extra owner action:

1. **Owner touches per week and median decision latency** (every answer is already an event).
2. **Pooled audit outcome**: of the artifacts the owner happened to open or was asked about — at most *two* a
   week, chosen from the riskiest — accepted versus rejected, with every rejection becoming a regression note.
3. **Background capacity used, and the share that ended verified.**

Plus one question a month: "is this saving you time — yes / no / unsure". Everything else in `EVALUATION` is
deferred until one of these three moves the wrong way.

---

## 8. Staged self-improvement: safe, and worth it?

**Safety.** The principle — boundary before loop, failure-driven change, a stop rule (`SELF_IMPROVEMENT §8`) —
is sound. The construction has four holes:

1. The boundary is OS-user separation, and the gate that evaluates a candidate runs the candidate. A candidate
   `relayd` is agent-written code that creates worktrees, holds tokens and launches the CLI. "Under yet
   another identity or, at minimum, outside the worker's sandbox" (`§3`) is not a specification.
2. The auto-merge class includes adapters and prompts (C15).
3. M1 already has relay modifying relay without any of this (C11).
4. Canary and ratchets assume a comparison the architecture cannot make (C17). Ratchets on noisy small-sample
   metrics ("may not worsen across a release", `§3`) will block at random; the owner will learn to sign off
   without reading. That is how the bar actually gets lowered.

**Worth it.** No, not in this form.

- The cited systems improve a scaffold around a *frozen* model against a benchmark oracle. Here the executor
  changes under the system weekly (the installed CLI was thirty patch versions behind the documentation on the
  day of the research, `notes/01` §0) and there is no oracle (`notes/07` §2.3 calls this "the single biggest
  gap"). A golden suite will mostly measure vendor drift.
- The evaluation is unaffordable on one serial session (§4.1) and usually returns "not detectable".
- The thing being improved is a few thousand lines the owner can change with an interactive session in twenty
  minutes. The apparatus to do it "safely" is larger than the thing.

**Most likely failure:** it is never reached, having cost design and roadmap attention; or, if built, it
becomes a weekly proposal-and-sign-off queue that adds owner load — the outcome the design's own evidence
predicts. The dangerous failure (silent bar-lowering) is less likely than the boring one.

**Replace S2–S5 with (SHOULD):**

- S0 kept as is: record failures.
- A weekly one-screen failure report, generated by script.
- Changes to relay are ordinary pull requests on a protected branch, merged by the owner, each with a test.
  GitHub branch protection supplies the "boundary" for free (`ARCHITECTURE §7` A5 says as much).
- A five-to-ten-task smoke suite run when the CLI version or a prompt changes (G15).
- Relay's repository is not a relay project until that has held for three months.
- Revisit anything more after six months of real use, with the stop rule of `§8` unchanged.

---

## 9. Top five changes before approval, in priority order

1. **Decide where real experiments run and what data they may use, then redraw the scenario honestly.**
   Promote the compute question from `DECISIONS H5`'s postscript to the first owner decision. Add the data
   registry and size classes (G2). Replace "re-run" verification for anything above class S. Remove the
   "experiment ran, +x" line from `ARCHITECTURE §4` and the "runs the reference scenario" claim from
   `ROADMAP M1` unless they become true.
2. **Close the isolation hole on the trading host.** No agent-written code ever executes as the owner:
   verification runs under a third unprivileged identity or off the Air (C9). Workers use clones, not
   worktrees of the owner's repositories (C10, G8). Specify how the worker is launched and killed (G9).
   Make restricting Muse's existing full-shell key (`SECURITY §2, §4.1`) an M0 blocker rather than "outside
   relay's scope" — while it exists, the threat model's exclusion ("code execution as the owner") is already
   violated by a principal the design calls untrusted. Give relay its own Telegram bot (G17). Add load
   protection for the trading service (G16).
3. **Make the state and authority model one consistent thing.** A single transition table, generated from or
   checked against the kernel's; `reviewed` either satisfies dependencies or plans stop being tasks (C2);
   every terminal reachable (C3); one owner for decomposition (C1) — for M1, a fixed research workflow.
   Static policy plus a dynamic grants table (C5, G10). A decision-class-to-channel table; Muse cannot
   approve merges; Muse-relayed statements are unconfirmed (C8, C16, G11). One verb list including cancel and
   reroute (C6).
4. **Specify the idea-to-contract step and the system's own LLM roles, and price them.** Templates,
   asynchronous triage, one-line owner confirmation above a budget (G1). Triage, reviewer and curator as
   budgeted, sandboxed, versioned system tasks (G3). Run the two cheap tests first: 20 real ideas through
   triage; 10 seeded-defect artifacts through the reviewer (assumptions 5, 6). Publish the verification
   overhead target (G4).
5. **Pre-register the build-or-stop rule, and cut measurement and self-improvement to what one person will
   sustain.** Baseline is A0+ with thresholds fixed in advance (§5a). Three ledger-derived metrics and two
   audits a week (§7). Pacer reduced to ceiling + reserve + owner ranking, with a meter-free cap as backstop
   (C12, C13). S2–S5 replaced by reviewed pull requests and a smoke suite (§8). Ask the vendor the terms
   question now (assumption 1).

---

## 10. Findings register

### Must fix

| ID | Finding | Cite | Fix |
|---|---|---|---|
| M1 | Reference scenario's experiment, baseline and re-run steps have no compute, data path or affordable verification; docs over-claim | `ARCHITECTURE §4, §6`; `ORCHESTRATION §5.2`; `ROADMAP M1`; `DECISIONS H5` | §9.1 |
| M2 | Verification executes agent-written code as the owner on the trading host | `ARCHITECTURE §2, §6`; `ORCHESTRATION §5.1` vs `SECURITY §4.2` | §9.2 |
| M3 | Worktree model incompatible with separate-user isolation; worker launch mechanism unspecified | `ARCHITECTURE §3`; `INTEGRATIONS §3`; `SECURITY §4.2` | G8, G9 |
| M4 | Muse's existing full-shell key treated as out of scope | `SECURITY §2, §4.1` | M0 blocker |
| M5 | Lifecycle is not executable: `reviewed` cannot satisfy dependencies; unreachable terminals; decomposition unowned; `proposed` approval undefined | `ORCHESTRATION §2, §3, §5.2`; `ARCHITECTURE §4` | §9.3 |
| M6 | Policy is both read-only and written at runtime; no store for grants | `ARCHITECTURE §2`; `RESOURCE_MANAGEMENT §5`; `ORCHESTRATION §7.3–7.4`; `SELF_IMPROVEMENT §6` | G10 |
| M7 | Untrusted Muse may resolve R2 (merge) and inject `stated` memory; decision kinds have no channel rule | `INTEGRATIONS §4`; `ORCHESTRATION §7.1`; `MEMORY §4.3` | G11 |
| M8 | Idea-to-contract and all control-plane LLM roles are unspecified while the control plane is called deterministic | `ARCHITECTURE §2, §3`; `ORCHESTRATION §1` | G1, G3 |
| M9 | No pre-registered criterion for building M1 after the baseline; baseline is the weakest native option and is hand-logged | `ROADMAP M0`; `EVALUATION §2`; `ARCHITECTURE §7` A0 | §5a |
| M10 | Relay's own repository is an M1 dogfood project with no self-modification gate | `ROADMAP M1`; `ORCHESTRATION §5.2`; `SELF_IMPROVEMENT §6` | Remove from M1 |
| M11 | Auto-merge class contains the spend guard and the acceptance bar | `SELF_IMPROVEMENT §3, §6`; `INTEGRATIONS §3` | Exclude adapters, preflight, reviewer and triage prompts |
| M12 | Reviewer effectiveness is the central bet and is untested though cheaply testable | `ORCHESTRATION §4`; `CRITICAL_REVIEW §2.1` | Seeded-defect test before M1 |

### Should fix

| ID | Finding | Cite | Fix |
|---|---|---|---|
| S1 | Pacer design contradicts its own simulation; propensities meaningless for a deterministic policy | `RESOURCE_MANAGEMENT §5–7`; `ROADMAP M2`; `DECISIONS D18` | §4.1 |
| S2 | M1 ceiling needs a meter that arrives in M2; no meter-free backstop | `ROADMAP M1, M2` | Attempts/day, session-hours/week |
| S3 | Weekly owner load and unpowered statistics | `EVALUATION §1–7`; `ORCHESTRATION §7.4` | §7 |
| S4 | Self-improvement S2–S5 unaffordable and mostly ceremonial | `SELF_IMPROVEMENT §2, §5, §6`; `ROADMAP M3–M4` | §8 |
| S5 | Interactive sessions outside ledger and memory | `CRITICAL_REVIEW §2.3` | G7 |
| S6 | No routing rule, reroute or cancel | `ARCHITECTURE §2, §4` | G6 |
| S7 | Digest recipient ambiguity; evidence links unopenable | `ORCHESTRATION §8`; `ARCHITECTURE §10` | G12 |
| S8 | No Muse-side contract | `INTEGRATIONS §4` | G13 |
| S9 | Verification cost unbudgeted | `ORCHESTRATION §4`; `DECISIONS D6` | G4 |
| S10 | Value estimates and value-weighted north star | `RESOURCE_MANAGEMENT §5`; `EVALUATION §1` | G5 |
| S11 | Cross-lingual retrieval gap known from the spike, deferred to a self-improvement anecdote | `MEMORY §5.2, §9`; `SELF_IMPROVEMENT §7` | G18 |
| S12 | Evidence over-reads E1–E5, E7–E9, E11 | §6 | Correct the sentences |
| S13 | Login expiry, CLI drift | `INTEGRATIONS §3`; `RESOURCE_MANAGEMENT §3` | G14, G15 |
| S14 | Egress control has no mechanism; two-of-three rule narrower than stated | `SECURITY §3, §4.2, §6` | G19 |
| S15 | Trading service protected against memory only | `ARCHITECTURE §6` | G16 |
| S16 | Canary and ratchet semantics | `EVALUATION §9`; `SELF_IMPROVEMENT §2.6, §3` | Drop until there is something to compare |
| S17 | Scale stated two ways; throughput of one session never computed | C7 | State a throughput budget |
| S18 | Verification profiles have two homes | C18 | Policy is canonical; vault may propose |
| S19 | Triage in the capture path conflicts with one-session rule | `ARCHITECTURE §3, §4, §6` | Asynchronous triage |
| S20 | Vendor terms question left optional | `DECISIONS H3`; `RESOURCE_MANAGEMENT §2` | Ask before M1 |
| S21 | Line-count estimates and the "thin" label | `ARCHITECTURE §2`; `ROADMAP` "Engineering size" | Module budget; stop rule at 4k for M1 |
| S22 | Inherited positions wrongly dropped | §5 table | Restore the first five |

### Matter of taste

| ID | Point |
|---|---|
| T1 | Event-sourced rebuild versus plain audit log. |
| T2 | Six evidence levels where three are used. |
| T3 | Rich memory front matter: cheap to carry, but each field is a promise. |
| T4 | Telegram versus the vendor's own phone push for Claude-only decisions. |
| T5 | Component naming (pacer / scheduler / dispatcher; verification gate / release gate / evaluation environment) — pick one glossary. |
| T6 | "Work ledger" positioning: fine, and narrower than the brief; the owner should confirm he accepts that. |
| T7 | No dashboard: acceptable if G12 is answered. |
| T8 | Two reporting paths for workers (C21): choose stdout manifest for local workers. |

---

## 11. What the design gets right (short)

- Native baseline before code, and explicit `[to verify]` labels instead of assumed vendor behaviour.
- Plan-limit exhaustion as a waiting state; the zero-spend preflight (API key in the environment, headless
  Fable billing) — real traps, correctly identified.
- Self-report is never evidence; evidence binds to an artifact hash; criteria can be tightened by an agent and
  loosened only by the owner.
- Muse is not the owner; consequential answers need an authenticated channel; forced-command key.
- No workflow engine, no agent framework, no vector or graph database, no memory product.
- Memory writes are proposals; scope filtering happens before ranking for restricted data.
- Reboot, FileVault, disk and backup named as preconditions; no replay of missed schedules after downtime.
- The spikes are honest: frozen inputs, mutation-checked tests, and a simulation write-up that reports the
  results that went against the design.
- A written stop rule for self-improvement.
