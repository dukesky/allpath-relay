# DECISIONS

Architecture decision records for Phase 1. Each: the decision, options, recommendation and why, trade-off,
what is unverified, and whether the owner must decide. All are **proposed** pending the owner's architecture
review. Entries marked *(revised)* changed after the two independent reviews; the reasons are in
`CRITICAL_REVIEW.md` Part 3.

## Summary

| # | Decision | Recommendation | Owner? |
|---|---|---|---|
| D1 | Overall shape | Thin control plane; execution rented from isolated environments | No |
| D2 | Build at all? *(revised)* | Run vendor-native + glue for two weeks against thresholds fixed in advance; build only if they are met | No |
| D3 | Orchestration engine | None; hand-written SQLite state machine with leases | No |
| D4 | Graph, loops, decomposition *(revised)* | Acyclic deps between tasks; bounded attempts inside; **fixed workflow templates**, not model-driven decomposition | No |
| D5 | Multi-agent structure | One writer per task; independent review; no role pipeline, no debate | No |
| D6 | Definition of done *(revised)* | Evidence bound to artifact hashes; `done` labelled *verified* or *reviewed only*; checks never run on the control plane | No |
| D7 | Memory store | Markdown in git + SQLite ledger + derived FTS index | No |
| D8 | Memory writes *(revised)* | Typed proposals through a deterministic applier; behaviour-steering items inactive until the owner confirms | No |
| D9 | Retrieval *(revised)* | Scope filter → lexical with CJK bigrams and bilingual keywords → transparent ranking; dense stage only on a measured gap | No |
| D10 | Task ledger format | SQLite canonical; readable projection per project | No |
| D11 | Runtime *(revised)* | Python 3.12+, `uv`, `launchd` daemon under its own account `relay` | No |
| D12 | Interfaces *(revised)* | CLI over SSH first; HTTP and MCP when a client needs them; no A2A | No |
| D13 | Authority *(revised)* | Static policy file + dynamic `grants` table written only from the owner's channel | No |
| D14 | Muse *(revised)* | Files, asks, narrates; never approves. Forced-command key; capped submissions | Partly (H4) |
| D15 | Owner's channel *(revised)* | Relay's own Telegram bot, hardened; the only place approvals happen | Partly (H4) |
| D16 | Where execution runs *(revised)* | **Never on the Air.** Vendor cloud sessions by default; Pro worker later; optional dedicated box | **Yes (H2)** |
| D17 | Where experiments run, on what data | Declared size classes and a data registry; full-scale runs are a compute decision | **Yes (H1)** |
| D18 | Reaching cloud assistants *(revised)* | No endpoint on the Air; GitHub mailbox is a candidate pending a test | **Yes (H2)** |
| D19 | Use of the subscription | Official client only, owner's own work, pinned background model, backstop caps; ask the vendor | **Yes (H3)** |
| D20 | Scheduling v1 *(revised)* | Weekly ceiling + interactive reserve + owner's project ranking, oldest first; no value estimates | No |
| D21 | Autonomy *(revised)* | Tiers by action; decision classes by channel; three levels per project, pooled promotion rule | No |
| D22 | Self-improvement *(revised)* | Kept as a direction; near term it is owner-merged pull requests with regression cases and a smoke suite | No |
| D23 | Evaluation *(revised)* | Three ledger-derived numbers and at most two audits a week | No |
| D24 | Relationship to `allpath-agent` | Separate | **Yes (H4)** |
| D25 | Ambition and positioning | Personal tool first; narrower positioning | **Yes (H5)** |
| D26 | Inherited prototype | Reference only; several of its positions restored | No |

---

## D1 — Shape

- **Options:** vendor-native plus glue (A0+); thin ledger and dispatcher (A1); the inherited design (A2);
  framework stack (A3); a personal-agent platform (A4); GitHub as ledger (A5). `ARCHITECTURE.md` §7.
- **Recommendation:** A1, conditional on D2, with GitHub carrying branches, checks and pull requests.
- **Why:** the custom remainder that vendors will not build for one person across vendors is small.
- **Trade-off:** dependence on vendor sessions and plan terms.

## D2 — Build at all? *(revised)*

- **Options:** build now; baseline first with a diary; baseline first with thresholds.
- **Recommendation:** two weeks of A0+ and the rule in `ROADMAP.md` M0. If no threshold is met, stop.
- **Why:** every alternative lacks something, so "a list of what was missing" always justifies building. The
  discipline demanded of later changes — fix the metric and threshold first — applies most to this one.

## D3 — No workflow engine

Hand-written SQLite state machine with leases and fencing. Engines checkpoint at step boundaries and re-run
interrupted steps; the session and git are the checkpoint. Revisit DBOS if lease bugs recur.

## D4 — Graph, loops, decomposition *(revised)*

- **Recommendation:** dependencies acyclic between tasks; iteration a bounded list of attempts; the graph for
  a piece of work comes from a **fixed workflow template** instantiated by code; agents may propose extra
  tasks under a narrow auto-approval rule.
- **Why:** the first draft left decomposition owned by nobody and let a plan's `reviewed` state block the work
  it planned. The inherited design's "fixed research workflow first, general graph later" was right.
- **Trade-off:** templates will be too rigid for some work; model-driven decomposition is deferred, not ruled
  out.

## D5 — One writer, independent review

The executor uses its own subagents internally; relay enforces author/reviewer separation. Evidence: gains
only on decomposable read-heavy work, losses on sequential work; judges prefer their own output; debate is
unreliable. **Unverified and central:** how well a fresh-context reviewer catches false "done" — measured in
`prototype/spike_reviewer_catch/` and again on real artifacts in M0.

## D6 — Definition of done *(revised)*

Evidence levels E0–E4 bound to artifact and criteria hashes; profiles per work type held in policy; research
verification by re-run only for small experiments and by recomputation above that; test-diff inspection;
criteria ratchet. `done` satisfies dependencies and carries a label, *verified* or *reviewed only*.
**No agent-written code executes on the control plane**: checks run in CI or a worker-class environment.

## D7 — Memory store

Curated memory as Markdown in git; episodes in the ledger; derived full-text index. Independent evidence does
not favour memory products at this scale. Trade-off: hard deletion from history is a deliberate operation.

## D8 — Memory writes *(revised)*

Typed proposals; a deterministic applier with monotonic rules on sensitivity, scope and epistemic status;
items that steer behaviour inactive until confirmed; statements relayed by assistants are unconfirmed; no
model in the write path at first.

## D9 — Retrieval *(revised)*

Scope and validity filter first; FTS5 with CJK bigrams; **bilingual keywords written at creation**; small pack;
search tool where the executor can reach it. The spike showed the tokeniser failure and cross-lingual misses;
it did not validate ranking weights, and its paraphrase result is true by construction.

## D10 — Task ledger format

SQLite canonical with a readable per-project projection. Plain backlog files are used directly in the M0
baseline.

## D11 — Runtime *(revised)*

Python 3.12+, `uv`, one `launchd` daemon running as a dedicated standard account `relay` with its own
toolchain. Not the owner's account, which also runs the trading service.

## D12 — Interfaces *(revised)*

One transport in M1 — the CLI, locally and over SSH. HTTP and MCP are added when a client requires them. A2A
is not used.

## D13 — Authority *(revised)*

Static, hand-edited policy for ceilings and definitions; a `grants` table in the ledger for everything that
changes at runtime — modes, standing merge grants, precedent rules that confer authority, autonomy levels —
written only from the owner's authenticated channel and bounded by the static ceilings. The first draft's
"read-only policy" could not hold runtime grants; the inherited design's `grants` table was right.

## D14 — Muse *(revised)*

Muse submits (tagged, capped at tier R1, named projects, daily limit), reads status and a fixed-field digest,
and relays clarifications. It resolves nothing. Reason: it reads untrusted content and is indistinguishable
from the owner on the tailnet. Its existing general SSH key to the Air must be restricted before anything else.

## D15 — The owner's channel *(revised)*

Relay's own Telegram bot (the trading service has its own): cards rendered by code, buttons bound to decision
id, content hash and a single-use nonce, R3 defaults to "do nothing", stale approvals expire. A second kill
path over SSH.

## D16 — Where execution runs *(revised)* · needs the owner (H2)

- **Options:** (a) vendor cloud sessions for GitHub-hosted projects, plus a worker account on the Pro for
  local projects; (b) a dedicated always-on worker box; (c) workers on the Air under a separate account, after
  hardening.
- **Recommendation:** (a) to start; (b) if always-on local execution proves worth a fixed cost; not (c).
- **Why:** the security review found the first draft's isolation on the Air was not real without root-level
  changes to the production host, and that the draft had the control plane executing agent-written code.
- **Trade-off:** no always-on local execution at the start; execution projects depend on GitHub and the
  vendor's cloud.
- **To verify:** driving cloud sessions unattended (M0 tests 1–3).

## D17 — Experiments and data · needs the owner (H1)

- **Recommendation:** experiments declare a size class (S: minutes on a CPU; M: the Pro; L: rented); policy
  holds a data registry; a task cannot be dispatched to a host not allowed for its data or too small for its
  class; class L is a spend decision.
- **Why:** the reference scenario's central step had no compute and no data path in the first draft.

## D18 — Reaching cloud assistants *(revised)* · needs the owner (H2)

No tunnel that delivers internet requests to the Air. A private GitHub repository polled outbound is the
candidate transport for ChatGPT and dots, pending a ten-minute test; email and paste are fallbacks. Nothing
arriving that way can resolve a decision.

## D19 — Use of the subscription · needs the owner (H3)

Official client only; owner's own work; pinned non-Fable background model; attempts-per-day and
session-hours-per-week backstops; usage credits off; ask the vendor in writing before M1. Residual risk in
`RESOURCE_MANAGEMENT.md` §2.

## D20 — Scheduling v1 *(revised)*

Weekly ceiling, interactive reserve, owner-ranked projects, oldest first. No value estimates, no pacing curve,
no generators. The simulation found the reserve decides outcomes and ordering barely matters at realistic
load.

## D21 — Autonomy *(revised)*

Tiers R0–R3 from the action; a decision-class-to-channel table; three levels per project starting at "owner
sees every result"; *N* consecutive accepted audits propose promotion, any rejection demotes.

## D22 — Self-improvement *(revised)*

Kept as a formal direction with stages S0–S5, but near term it is: record failures, a weekly script report,
changes to relay as owner-merged pull requests with regression cases and a smoke suite on a protected branch.
relay's repository is not a dispatched project before M3. Auto-merge, if ever, is documentation only.
**Disagreement on record:** the design reviewer judged the staged plan "not worth it in this form"; the
direction is kept because the owner asked for it, in the reviewer's near-term form, with a stop rule.

## D23 — Evaluation *(revised)*

Three numbers from ledger events, at most two audits a week, one monthly question. Everything else deferred.

## D24 — `allpath-agent` · needs the owner (H4)

The owner's existing chat agent overlaps relay's surfaces, not its ledger. Keep them separate.

## D25 — Ambition · needs the owner (H5)

Personal tool first, positioned as a work ledger with evidence-gated completion; decide on open-sourcing after
M2 with real usage data.

## D26 — Inherited prototype

Kept under `reference/`. Not extended. Restored from it: authorisation as data with expiry; deterministic
routing with the model as candidate only; a fixed workflow first; a meter-independent cap as backstop; an idle
system makes no model calls; a written contract for Muse; saying plainly what a phone cannot open.

---

## Decisions taken on 2026-12-19 under the owner's delegation

On 2026-12-19 the owner set the first milestone himself and said to make the remaining calls for him
("你来帮我做决定，帮我检测"). These are recorded as mine, made on his behalf; he can reverse any of them.

| # | Decision | Why | What would change it |
|---|---|---|---|
| D27 | **Milestone 1 is the owner's: one front door through Muse.** Say it to Muse; relay routes it to an agent; results from every agent come back to one place that Muse reads out. This answers H5 and replaces the build-or-stop gate for M1. The native-baseline scorecard stays as a comparison, not a gate. | The owner's explicit instruction. | The owner. |
| D28 | **Execution for milestone 1 is a worker on the Pro that pulls tasks; the Air stays control-plane only.** Cloud sessions become the default once the hands-on test of starting them unattended passes. Answers H2. | Worker pull needs nothing unverified beyond a signed-in CLI. Starting cloud sessions from a daemon is a preview feature we have not exercised. The Air still hosts the trading service. | T01 passing; or the Pro being asleep too often to be useful. |
| D29 | **"Triggering ChatGPT" means two different things.** Codex (same subscription) is started by the worker like Claude Code. A ChatGPT *chat* cannot be started by any program, so it is a hand-off card the owner carries, with the result pasted back. | No API reaches a personal account's chats (research note 02). Pretending otherwise would break the first week. | A working email-to-dot or connector path on the owner's plan (to verify). |
| D30 | **Agents reach Muse by Muse reading, not by push.** Muse runs `digest` / `inbox` when asked and on its own schedule. Push by mail to Muse's address is a later test. | Muse has no inbound API. | The mail path proving reliable and not asking for confirmation each time. |
| D31 | **Muse files, asks, clarifies and reads back. It never approves.** Clarifying "which project" is allowed through Muse; anything that waits on the owner is answered on the owner's own channel (the CLI over SSH until relay's Telegram bot exists). | Unchanged from D-series; clarification is not authority. | — |
| D32 | **Memory for milestone 1 is the vault plus confirmed rules.** Markdown files are the source of truth; the index is derived; only owner-confirmed rules steer executor choice or force a hold; each owner decision is recorded automatically as a plain record. No embeddings, no model-written memory. | The retrieval spike showed lexical search with character bigrams is adequate at this size; unconfirmed steering is the main poisoning path. | Paraphrase misses in real use; more than a few hundred items. |
| D33 | **Milestone-1 triage is deterministic.** The tool-less model triage (prompt v0, tested on synthetic ideas) joins after a signed-in executor exists and after the test on twenty real ideas. | Keeps the first loop free of model calls on the control host and of unmeasured behaviour. | T11 results. |
| D34 | **relay on the Air runs under its own macOS account `relay`,** and Muse's key for relay lives in that account, not in the owner's. Muse's existing unrestricted key on the owner's account is restricted or removed first. | The Air preflight on 2026-12-19 found keys on the owner's account with no command restriction (the assistant's was bound to a fixed list of commands the same day; the other is the owner's own). A parsing bug in a gate under the owner's account would sit next to the trading credentials. | A dedicated control host. |
| D35 | **Results are labelled `reported` until review exists.** The digest says so in words. Independent review (prompt v0, two rounds tested) is the first addition after the loop works with real agents. | Honest labels cost nothing; a silent "done" is the failure the project exists to remove. | — |
| D36 | **relay on the Air runs under the owner's account inside a sandbox, not under a separate account** (revises D34, owner's call on 2026-12-19). The fixed-verb gate starts relay with no network, read access to its own code and write access to its own data folder only. No daemon on the host: each call does one dispatcher pass. | Creating and maintaining a second account was the owner's chore; the sandbox was measured on this host the same day (owner files, browser profile, keychain folder, other processes, loopback services and the internet all blocked for relay). relay is about 1,200 lines of standard-library code with no third-party program and no agent. | A separate account (kept as the fallback if `sandbox-exec` goes away: the verbs then fail closed). |
| D37 | **Memory, first cut in use** (2026-12-19). (a) A brief carries the project's last three finished tasks, request and result quoted: the thread lives in the ledger, not in a vendor's session. (b) The owner's confirmed global rules may attach words to a project when the request names none. (c) An assistant may pass on something to remember; it is stored verbatim as a proposal with no keywords and no effect, and only the owner's confirmation, where keywords and effect are set, makes it count. (d) The ids of everything put into a brief are logged with the lease. | The executor starts in a fresh copy each time, so a vendor session cannot be resumed there, and a thread kept by one vendor would not follow the work to another. Routing by rule lets the owner teach the router in his own words without a config change. Confirmation by the owner alone closes the path by which a relayed or injected sentence becomes a standing rule. | Resuming the vendor's session (tied to one folder and one vendor). Letting the assistant confirm, or activating relayed facts at once (memory poisoning). A model that extracts memories from results (errors enter at write time; deferred until the queue outgrows the owner). |
| D38 | **A code change ends as a local branch that the worker makes, and nothing else** (2026-12-19). The executor edits a throwaway copy with edit tools and no shell; the worker compares the copy with what it wrote, builds one commit on the copied commit with plumbing commands (hooks, filters, signing and user config off), and creates `relay/<task id>`. No checkout, no push, no merge, and no code from the repository is run. The report leads with what the worker observed; the executor's account follows under a separator. | The owner's checkout and uncommitted work are never at risk from a task; a branch is reversible and reviewable, so it can start without asking, while pushing and merging stay his call. The worker's observations are the only part of a result that is not an agent's claim. Running the changed code needs confinement first: on this machine a shell or a test run can read the owner's other files. | Letting the executor commit in a worktree of the real repository (hooks and config run as the owner; a 3 GB checkout per task for one project). Opening a pull request automatically (outward-facing). Giving the executor a shell now (no confinement yet). |
| D39 | **Code from a repository runs only inside the sandbox, and a check's verdict is the worker's observation** (2026-12-19). `relay/confine.py` wraps a command in a default-deny macOS sandbox profile: the workspace and a private temp folder, the named tool folders read-only, no network unless asked, nothing else under any home folder. After a write task the worker runs the project's check in a clean copy of the new commit, never unconfined; a failure is compared with the base commit, and only a failure the change caused fails the task. | A test run is arbitrary code written by an agent, started under the owner's account. The sandbox was measured on this machine before use (`research/notes/08`), including what it does not stop: with network on, a confined program can send what it can read anywhere, and its own sign-in is inside. The base-commit comparison keeps an already-red suite from blaming the change. | Running checks unconfined (the owner's files and keys are readable). A container or VM (heavier than this needs, nothing installed). Trusting the executor's own statement that tests pass (that is a claim, not an observation). |
| D40 | **A change is read by a second agent from another vendor, and its verdict is an opinion** (2026-12-19; the owner allowed his private repositories' code to go to that vendor). The worker starts the reviewer from its own config, inside the sandbox, in a read-only copy of the new commit, after the check and only if the check did not fail. `approve` raises the label from `reported` to `reviewed`; `concerns` or an unclear answer leave it; neither fails the task, and the reviewer cannot touch the branch. The reviewer's reasons are shown under their own heading. | A different model catches what the author's own summary will not say; keeping it read-only and confined means a reviewer that is talked round by text in a diff can at worst approve wrongly, which the label already says is an opinion. Done inside the worker's run, not as a separate task, because it needs the commit, the diff and the observations that only the worker has, and it keeps the ledger unchanged. | A review task routed through the ledger (right once reviews need their own retries and budgets; more machinery than one reviewer needs today). Letting concerns fail the task (a wrong reviewer would then block good work; the owner sees the concerns either way). The same vendor reviewing its own work. |
| D41 | **A broken check or review concerns go back to the executor, for a bounded number of rounds** (2026-12-19). `max_rounds` per write executor (2 on the Pro). A further round starts only if the previous one made a commit that broke a check passing on the base, or drew `concerns`; the executor gets a fresh copy of its own last commit and the check's output and the review quoted as data; its changes are one more commit, and the branch moves only from the commit this task put there (compare-and-swap). The check always compares with the original base; the review always reads the whole change against it. Every further round counts against the worker's daily limit, and a time budget stops new rounds. | This is the owner's loop (do, check, independent review, fix) with the owner kept out of everything but the result. Bounds on rounds, time and the daily count keep a reviewer that never approves, or a test the executor cannot fix, from spending the plan. Retrying never on `failed-before`, `unclear` or a check that did not run keeps the loop from chasing problems the change did not cause. | Unbounded loops until approval (a wrong reviewer would steer the code away from the request). A new ledger task per round (the round needs the previous commit and feedback that only the worker has). Letting the reviewer's concerns override the owner's request (they are data to the executor, and the owner reads them). |
| D42 | **The owner's own channel is a Telegram bot that relay runs; the assistant states the task's kind; research goes to the second vendor's agent** (2026-12-19). The bot pairs to one private chat and user, signs its buttons, sends plain text, and runs on the control host in a sandbox that allows port 443 and DNS only; it pushes results, decisions and memory proposals and takes approvals. `--kind` picks the executor before keyword routes. Research runs in the Codex CLI with web search inside our sandbox, on the owner's existing subscription. | Nothing can push into the assistant's app, so results reach the owner on a channel relay owns, and approvals stay off the assistant as designed from the start. Keyword routing misrouted a real request. Research needs the web, which the coding agent is not given; the second vendor's agent has search built in and costs nothing extra. | Pushing into the assistant's app by driving its window (a debugging hack: the dev machine must be awake and it interrupts the owner's chats). A paid chat-product API (extra cost). Letting the assistant approve (it can be talked into anything by what it reads). |
| D43 | **The assistant passes on the owner's decisions, within limits; Telegram becomes an audit trail** (2026-12-20, the owner's choice). With `relay_owner_decisions` in its principal's config, the assistant may answer a decision (`answer … --owner-words`) or confirm or retire a memory proposal (`mem-decide … --owner-words`) only with the owner's own words from that conversation, which relay records in the event log and in the decision memory item. Never above tier R2 whatever the config says; never a memory item with keywords or an effect; never in a project the assistant cannot see. Each one sends the owner a Telegram record after the fact (`notify.push: audit`); nothing else is pushed there. | The owner wants one place to talk to, and that place is the assistant. The risk D42 named is real (the assistant reads web pages and mail and could be told to approve), so the change is bounded rather than open: only reversible tiers, the owner's words on record, an after-the-fact record on a channel the assistant cannot write to, and `/pause` there to stop new work. | Keeping approvals on Telegram (the owner said no). Letting the assistant approve anything (R3 covers money, deletion, production and permissions). A one-time code read out by the owner (it would have to travel through the assistant too, so it proves nothing). |
| D44 | **Projects can live in ChatGPT; the assistant can list projects** (2026-12-20). A project may say `home: chatgpt` (default `repo`) and `excluded_executors`; an executor a project excludes gives way to the project's default, so a ChatGPT project, which has no checkout on any worker, never reaches the write executor. Its changes go to the `chatgpt` hand-off through `kind_executors`; its questions go to the read-only executor, which answers from relay's memory alone. A new verb `projects` (assistant and owner) lists the visible projects with title, aliases and home. | The owner asked that his ChatGPT projects be known to relay; the assistant knew only the coding projects and had no way to list any. The list was read once, by hand, from the owner's ChatGPT sidebar in his own browser at his request, together with the non-work parts of ChatGPT's memory summary. Projects about his employment were not registered and the employer sections were not imported. Not chosen: reading ChatGPT on a timer (no API; driving the page would be brittle and close to working around the platform); a data export (conversations in bulk, work material included, and no memory summary). | An official way to read ChatGPT projects or memory; the owner wanting the list kept in sync rather than refreshed on request. |
| D45 | **ChatGPT is synced from an inventory, by a tool with screens** (2026-12-20, the owner asked for sync). Someone with the owner's consent reads his ChatGPT read-only and writes an inventory (project names, memory-summary sections). `tools/sync_chatgpt.py` plans and, with `--apply`, carries out: new names become `home: chatgpt` projects with fixed safe settings; changed sections become confirmed `fact` items replacing the previous ones; nothing is ever removed. | Facts steer nothing, so confirming them unattended stays within D43's line; projects get the tier cap and exclusions of D44. Screens: a private work-pattern list, the importer's hold-back screen, sentences with amounts dropped, sections the owner keeps by hand skipped. A guard refuses a read that lost most known projects. The reading itself is an agent in the owner's browser, so a page change costs a run, not a wrong import. | An official export of projects or memory; the owner choosing a different cadence or wanting each change confirmed. |
| D46 | **The assistant hears about every task it may see finish** (2026-12-21, the owner asked why it was silent). A principal with `copy_results: true` gets a `result` message for any task in a project it can see, whoever filed it; `filed_by` says who did. Its inbox entries now carry the first 120 characters of the request and 300 of the summary, as quoted data. Rule 14 asks it to tell the owner what finished each time he talks to it, then acknowledge. | The owner talks only to the assistant, but results of tasks he or another agent filed went only to him and to the filer, and the assistant was never told to read its inbox. Copies are per principal and per project visibility, so a restricted project never reaches it; acknowledgements stay separate per audience. It is still pull: relay cannot push into the assistant's app. Corrected the same day: the gate log shows the assistant already polls `digest` every half hour, day and night, on a timer of its own, so it could report unprompted; rule 14 only asked it to when the owner talks to it, and rule 15 (same day) extends that to every poll. | A way to push into the assistant's app; rule 14 extended to the half-hourly poll; the owner finding the reports noisy. |
| D47 | **A result cannot be used up without the owner being told** (2026-12-22, he was never told of a finished task). A principal with `reports_to_owner: {"quiet_hours": [23, 8]}` gets no messages from `inbox` in those hours, only a count, and cannot acknowledge; outside them `inbox` says what is owed, and `ack` is refused without `--told-owner`, which is recorded as a `told_owner` event. | Rule 15 asked the assistant to wait for the morning, then report, then acknowledge. A separate nightly run of the assistant read the inbox at 03:14 and acknowledged the message; by 08:00 there was nothing left to report. A rule in the assistant's memory does not bind all of its runs; the ledger does. The flag is still the assistant's word, not proof of delivery. | The assistant acknowledging without telling him, which would call for a reminder from relay's own channel; the owner wanting results at night. |
| D48 | **The owner answers a result with one sentence: fine, or do it again like this** (2026-12-23, the owner's go-ahead). `feedback <task> accept` records his verdict. `feedback <task> redo` files a linked task (`redo_of`) with his words, on the same project, executor and kind. Its brief carries the first request, his earlier remarks and the last result; the reviewer judges against the same whole request; a write task starts from the tip of the earlier attempt's branch and lands on a new branch, while checks, review and report still compare with the original base. The assistant may pass a verdict on only with his own words (up to 2,000 characters), under `relay_owner_decisions`, in projects it can see. | This is the loop he does by hand ("I check, then I say another round"), and it was a fresh task that knew nothing of the last one. A redo grants nothing a new task would not: it goes through triage, so tiers, holds and the daily limit apply, and holds are matched on the first request too, so "shorter" cannot slip past a rule that stopped the request. Hence no Telegram record, unlike D43; the event log has the words. Comparing with the original base means a breakage left in from the first attempt still fails the check. One live redo per result, so a repeated or late remark cannot start two. Silence is not acceptance: results nobody judged stay unjudged, which keeps the rework figure honest. | The assistant passing on verdicts he did not give; remarks that need more than one task; him wanting a redo to go to a different executor. |
| D49 | **A progress card per project, written from the owner's own sessions** (2026-12-23, the owner's go-ahead, one project first). The worker, when idle, reads what was said in the opted-in project's Claude Code transcripts since the last card, blanks secret-shaped text, and has a tool-less model rewrite the card: goal, done, decided, waiting on the owner, next. The control plane keeps one card per project and gives it to the assistant (`progress`), to the digest in short, and to every brief. | Long projects live in sessions relay knew only by their end, so neither the assistant nor an executor could carry on. A card is cheaper and fresher than resuming a session of tens of megabytes. Scanning files was chosen over the session-end hook because desktop sessions stay open for days. Raw conversation never reaches the control host. | The redaction is patterns, not a guarantee; a card may be wrong and is labelled as background. The card reaches the assistant's vendor. Widening it to another project is the owner's decision, project by project. |
| D50 | **An executor may stop and ask, with what is needed to decide** (2026-12-23). It ends its run with one question, 2 to 4 options and what each means, a recommendation and background. The task waits, the assistant puts it to the owner and passes on his words, and a new run goes on with the decision in its brief. | Until now a run guessed or finished uselessly. A fresh run with the earlier findings avoids keeping a process alive for hours. The answer is recorded as a decision in memory and shown to the reviewer. | An answer steers and grants nothing: tier and holds are unchanged. Two questions a task at most. The question is the executor's text and is quoted. |
| D51 | **The assistant in front is a secretary, and replaceable** (2026-12-23, the owner's requirement). It should gather, filter and condense what comes up; add background to what he says before filing it; do small things itself; and combine several agents' results into one report. Any front end that can run one SSH command should be able to take Muse's place, so tasks, memory, rules and cards stay in relay. | This is what sets relay apart from one agent calling another: one entry for all projects, memory he owns, a second agent's check, subscriptions instead of API fees. | Partly built. Cards and questions give the assistant background. Not built: a separate field for the assistant's own additions when filing (today they would mix with his words), one report over several tasks, levels of urgency. No other front end has been tried. |
| D52 | **A project's whole history becomes a few lasting notes, and the assistant can read them** (2026-12-24, the owner asked for all his project sessions). `tools/import_history.py` reads every Claude Code session of a project, worktrees included, oldest first; a tool-less model carries at most 14 facts and decisions from part to part; someone reads the file before `--apply` stores them as confirmed items of that project. `progress` now returns a project's facts and decisions, so the assistant needs no new command. `private_memory` on a project keeps their text from the assistant. Cards are on for every registered project with a repository, have their own daily cap (`max_per_day`), and skip what matches the owner's work patterns. | A card looks back 14 days, so older projects had nothing. Facts steer nothing, so confirming them after a reading stays within D43's line. Not chosen: storing the conversations (large, and secrets would leave the worker machine); reading ChatGPT by driving its page (close to working around the platform): the vendor's own export is the way, and only the owner can ask for it. | Notes are a model's summary and age; they are not refreshed on their own. `private_memory` closes this one path: an answer an executor writes from that memory still reaches the assistant. A wrong or missing note found in use; the owner wanting a private project opened. |
| D53 | **The assistant must say what kind of task it files** (2026-12-24, the owner agreed). A submission without a kind, whose words match no route, is refused with instructions instead of falling to the read-only default. | He said "go on with the next step"; the assistant added the right background from memory but no kind, so a read-only executor wrote a plan and changed nothing. Only 2 of its 8 latest tasks carried a kind. A refusal teaches at the moment it matters; one more rule in the assistant's memory would not. Not chosen: making write the default (questions would open branches), or guessing from more keywords. | The assistant picking wrong kinds, or giving up after a refusal instead of filing again. |

Still the owner's alone: H1 (where real experiments run and whether the idea depends on work material), H3
(sending the written question to the vendor in his name), and anything that changes his accounts or the Air.

## The five questions for the owner

**H1 — Compute and data.** Where may real experiments run, and on what data? Options: the Pro only (mid-sized,
when awake); a budget for rented compute; small-scale only. Until this is answered the reference scenario
ends at "plan reviewed, code and a small-scale run verified, full-scale run not done." Related, and only you
can answer it: does the idea in your scenario depend on anything from work? If so it cannot enter this system.
*Recommended: the Pro for mid-sized runs on public or synthetic data; decide on rented compute per experiment.*

**H2 — Where work executes, and GitHub's role.** Accept that no agent runs on the Air, with vendor cloud
sessions as the default executor and private GitHub repositories carrying branches, checks and pull requests
for non-restricted projects? *Recommended: yes.* The alternatives are a dedicated worker box (a fixed cost,
always-on, local) or hardening the Air (not recommended while it hosts the trading service).

**H3 — Subscription posture.** Proceed with unattended work through the official client on the plan login
under backstop caps you set, claim the monthly API credits as a second pool, and ask the vendor in writing
whether this is within ordinary individual use? *Recommended: yes to all three; the question to the vendor
needs your go-ahead because it is sent in your name.*

**H4 — Entry and authority.** Muse as the preferred way to capture, never able to approve; relay's own
Telegram bot as the only place approvals happen; `allpath-agent` kept separate. And, before anything else:
restrict Muse's existing SSH key on the Air. *Recommended: yes.*

**H5 — Ambition.** Personal tool first, narrower positioning, a stop rule after the native baseline, and a
possible field-study write-up rather than an open-source framework from day one? *Recommended: yes.*

If the owner does not answer: the parts of M0 that touch no real account proceed (scripts, prompts, synthetic
tests). Nothing is dispatched unattended and no production host is changed.
