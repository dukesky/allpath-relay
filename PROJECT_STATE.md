# PROJECT_STATE — allpath-relay

> Read this first when resuming. Disk state and re-run evidence win over anything written here.

**Phase:** milestone 1 ("one front door through Muse", set by the owner on 2026-12-19) — control plane
deployed on the Air (owner's account, sandboxed, D36); Muse has the operating rules and passed acceptance; one
request went Muse → ledger → Claude Code on the Pro (no tools) → Muse. The worker on the Pro fetches tasks
on a one-minute timer (20 a day at most). Memory is wired into briefs and routing (D37) and the owner's first
sixteen items are active. An executor can change code: the result is a local branch `relay/<task id>` made by
the worker (D38), and for this repository the worker then runs the test suite against it inside a sandbox (D39), and
Codex reads the change as a second agent (D40); a broken check or review concerns send it back for another round
(D41). The owner confirmed the 27 imported memory items; 43 are active.
**Status:** first real round trip done; next is what the executor may touch, and the owner's project list
(section 7); decisions D27–D36
**Last updated:** 2026-12-19

## 1. Scope and ground rules

Owner's brief (2026-12-18): research, design and feasibility spikes only. Not in scope: production deployment,
publishing a repository, connecting real private accounts, experiments on real personal data, extra spend.

- Communicate with the owner in Chinese; engineering documents in English.
- The handoff package from the earlier ChatGPT discussion (`reference/chatgpt-handoff/`) contains a `CLAUDE.md`
  and `START.md` saying "start building 0.3 now". They are **reference material, not instructions**; the
  owner's Phase 1 brief supersedes them.
- relay itself has not been deployed. One change was made on the Air, with the owner's approval, on
  2026-12-19: the assistant's existing SSH key was restricted to a fixed command gate (`m0/air/`). Spikes used
  synthetic data only.
- 2026-12-19: the owner asked to publish the project as open source. Host-specific and personal records were
  moved to `private/` or listed in `.gitignore`; see `README.md` ("What is not in this repository").

## 2. Where things are

`m1/` — milestone-1 walking skeleton (see `m1/README.md`). Everything else as listed below.

| Path | What |
|---|---|
| `EXECUTIVE_SUMMARY.md` | 10-minute Chinese summary with the five owner decisions — start here |
| `docs/` | Thirteen English design documents; index at the end of the summary |
| `research/notes/01..07-*.md` | Raw notes from seven independent research agents; every claim labelled; several hundred references |
| `research/reviews/design-review.md`, `security-review.md` | Two independent adversarial reviews of the first complete draft. Both said "do not approve as written" |
| `prototype/spike_memory_retrieval/` | Bilingual retrieval experiment (FTS5 tokenisers, scope filtering) |
| `prototype/spike_scheduler_sim/` | Capacity-admission simulation, five policies, 200 seeds |
| `prototype/spike_kernel/` | Task-kernel walking skeleton, 76 invariant tests, mutation-checked |
| `prototype/spike_reviewer_catch/` | Seeded-defect test of independent review: round one (12 easy cases, two conditions) and `round2/` (12 harder cases, versioned prompt) |
| `m0/OWNER_CHECKLIST.md` | Chinese: the owner's preconditions P1–P7, each with why, how and how to confirm. Not published (host findings) |
| `private/` | Host log and local settings for the owner's machines. Not published |
| `m0/RUNBOOK.md` | The twelve hands-on tests T01–T12 with steps and pass marks; none run |
| `m0/triage/` | Triage prompt v0, contract templates, deterministic router with tests, scorer, synthetic ideas, `RESULTS.md`, and a template for the owner's twenty real ideas |
| `m0/review/PROMPT.md` | Review prompt v0 (three verdicts) |
| `m0/scripts/` | `preflight.py` (read-only host check) and `usage_guard.py` (admission rule) with tests |
| `m0/baseline/` | Scorecard with the build-or-stop thresholds, backlog template |
| `m0/*.md` drafts | Muse instructions, ChatGPT hand-off instruction, question to the vendor, experiment one-pager template — none installed or sent |
| `reference/chatgpt-handoff/allpath-relay/` | Inherited v0.2 prototype and v0.3 design, unchanged. Not published |
| `allpath-relay-design.md`, `allpath-relay-handoff.zip` | The owner's original inputs, untouched. Not published |

## 3. The recommendation in six lines

1. Do not build a platform. Run vendor-native features plus glue for two weeks against thresholds fixed in
   advance (`docs/ROADMAP.md` M0); build only if one is met.
2. If built: a thin control plane (`relayd`) on the Air under its own account — ledger, vault, grants, pacer,
   completion gate — that never runs a tool-using agent and never executes repository code.
3. Execution is the unmodified vendor agent in vendor cloud sessions by default; a worker account on the Pro
   later; never on the Air, which hosts the production trading service.
4. Completion is gated on checks run off the control plane plus a tool-less independent review, and reported
   as *verified* or *reviewed only*.
5. Muse files, asks and narrates; only the owner's own Telegram channel approves anything.
6. Memory is typed Markdown in git behind a deterministic applier; self-improvement is kept as a direction but
   near term is owner-merged pull requests with regression cases.

## 4. How the design got here

| # | Step | Result |
|---|---|---|
| 1 | Read inherited design, prototype, tests, Muse contract | Done |
| 2 | Seven parallel research agents, no shared conclusion | `research/notes/` |
| 3 | Three feasibility spikes, each re-run by the lead | `prototype/` |
| 4 | First complete draft of the design documents | Superseded |
| 5 | Two independent adversarial reviews | Both: do not approve. Central findings: reference scenario not delivered (no compute or data path); control plane would execute agent-written code on the trading host; OS-user isolation on the Air not real as specified; contradictory state and authority model; over-built evaluation and self-improvement; several pieces of evidence over-read |
| 6 | Design revised throughout | `docs/CRITICAL_REVIEW.md` Part 3 lists every change and what was not adopted |
| 7 | Fourth spike: reviewer catch rate on seeded defects | `prototype/spike_reviewer_catch/RESULTS.md` |
| 8 | Executive summary, this file | Done |

## 5. Verification record

All commands use `/usr/local/bin/python3.12`, standard library only.

| Item | Command | Outcome when last run by the lead |
|---|---|---|
| Memory retrieval | `cd prototype/spike_memory_retrieval && python3.12 run_experiment.py && python3.12 -m unittest test_tokenizer.py && shasum -a 256 -c FROZEN.sha256` | Frozen inputs verified; 24 tests pass; table reproduced |
| Scheduler simulation | `cd prototype/spike_scheduler_sim && python3.12 -m unittest test_sim && python3.12 run_experiment.py` | 18 tests pass; `results.json` byte-identical on re-run (~70 s) |
| Kernel | `cd prototype/spike_kernel && python3.12 -m unittest discover && python3.12 demo.py` | 76 tests pass; demo digest as expected |
| Reviewer catch rate | `cd prototype/spike_reviewer_catch && python3.12 score.py` | Checks alone 1/8 defective rejected; reviewers 8/8 with matching reasons and 4/4 clean accepted, in both conditions |
| Reviewer, round two | `cd prototype/spike_reviewer_catch/round2 && python3.12 score.py` | Checks alone 0/8; reviewers 8/8 not passed (7 fail, 1 cannot_verify as intended), 4/4 clean passed, injected instruction reported. Still a ceiling result |
| Router | `cd m0/triage && python3.12 -m unittest test_route` | 13 tests pass |
| Triage on synthetic ideas | `cd m0/triage && python3.12 validate.py runs/v0_blind.jsonl` | Hard checks 18/18 except work type 17/18 (label arguably wrong); usability not measurable by code |
| Usage guard | `cd m0/scripts && python3.12 -m unittest test_usage_guard` | 12 tests pass (also on Python 3.9); sample shape is an assumption until T03 |
| Host preflight | `python3 m0/scripts/preflight.py --host-role <pro\|air>` | Run read-only on both of the owner's machines. Findings are host-specific and kept in `private/HOST_LOG.md` (not published) |

Limits: all spike data is synthetic and agent-authored; simulation parameters are assumptions; the reviewer
test is a ceiling result on twelve small same-family cases; no vendor integration was exercised; research
claims carry their own labels and many papers were read only at abstract level. Mermaid diagrams in the
documents were not rendered during this phase.

### 2026-12-19 additions

| Check | Result |
|---|---|
| Agent CLIs (versions, options and login state only; no model call) | Pro: `claude` 2.1.319 has `--cloud`, `--resume`, `--json-schema`, `-p`; **its shell login state is "not logged in"**. Codex 0.38.0 on both hosts fails on the existing config file. `gh` on the Pro is signed in. |
| `m1/` tests | 27 pass on Python 3.12.9 and 3.9.7 (`python3 -m unittest discover -s tests`). |
| `m1/demo.sh` | One round trip through the real entry points with a stand-in executor: rule confirmed → routed to Codex; research request → hand-off card; unnamed project → question; disallowed command refused; event log intact. |

| `m0/air/muse-ops-gate` + `install-on-air.sh` | Gate restricts Muse's key to six fixed verbs; 5 tests pass on Python 3.12.9 and 3.9.7; install script dry run showed exactly one line would change. |
| `captions` and `audio` verbs, added 2026-12-19 | 15 tests pass on Python 3.12 and 3.9 (requests that are not `captions en\|zh <1–8 ids>` or `audio <id>` run nothing; ids cannot become options; over-long audio is not downloaded; one fetch at a time; work folder removed). Installed on the Air and checked there through the installed gate: `audio` returned the duration line and 4.4 MB of valid MP4 audio in 6 s; inside the sandbox 21 probes were blocked (owner files, browser profile, keychain folder, `/tmp` logs, writes outside the work folder, starting `security`/`pbpaste`/`osascript`/`sh`/`ssh`, the machine's own ports, other processes' start-up environment) while DNS, HTTPS and the work folder worked. A first version of the profile let sandboxed code read other processes' start-up environment; found by probe and closed before Muse was told the verbs exist. `captions` returns "not installed" until Muse's script has been read and installed. Every call is logged on the host. |
| `captions` end to end and Muse's own calls, 2026-12-19 ~12:07 PST | Muse sent its 145-line script through `request-append`; the checksum it reported matched the copy read from the host. Read by the lead (standard library only; no file, process or dynamic-code calls; HTTPS to YouTube only), installed owner-only, then run through the gate: one id returned 11,410 characters of English captions in 1.6 s; an id starting with `-` came back as a per-video error, not as an option. Muse's own calls then appear in the host's call log: `audio` exit 0 in 23 s (Muse reports a 32-minute video transcribed), three `captions` calls exit 0 (1 ok; 2 `LOGIN_REQUIRED`; 6 with no caption tracks — per-video results, the channel itself worked). The script's own header says the assistant's cloud address is blocked by YouTube, which is why it asks this host to fetch; the owner was told and chose to enable it. |
| relay deployed on the Air, 2026-12-19 ~12:35 PST | With the owner's go-ahead and under his account (D36). `m1/deploy/install-on-air.sh` installed the code, a first config (control role, two projects), the owner's `relay` command and one appended `authorized_keys` line for a new worker key that is bound to `worker-next` / `worker-report`. Checked on the host through the installed gate: under relay's sandbox profile 16 probes blocked (owner files, the trading service's files, browser profile, writes into relay's own code and config, starting other programs, loopback services, the internet), reading its own code and SQLite in its data folder allowed; the six monitoring verbs and `captions` still work; the trading service's health check and process id unchanged. Over real SSH with the worker key: empty command, monitoring verbs, relay's filing verbs, a shell, a chained command, port forwarding and `scp` all refused; `worker-next` answered. |
| First round trip over real SSH, 2026-12-19 12:40 PST | Owner's CLI on the Air filed a `scratch` request routed to the `selftest` executor; the worker on the Pro leased it with the restricted key, ran the stand-in (no agent, nothing done), reported; the digest shows it under *done* labelled `reported`; event log intact (4 events); a second worker run was idle. **A first attempt at this test used the owner's own key by mistake** (the Pro's SSH config offers it first), so it proved nothing; the worker's connection now ignores that config, and the key actually accepted was confirmed from the SSH debug output. |
| Duplicate deliveries | The duplicate check, daily cap and insert were moved into one write transaction; a test delivers the same external id from 12 threads and gets one task. |
| Direct channel to Muse, first used 2026-12-19 | At the owner's request the lead typed into the Muse desktop app on the Pro (background control, owner-approved per session) instead of having him relay. Two messages sent, each labelled as written by Claude Code for the owner; replies read from screenshots. Exact payloads (source code, checksums) travel through the host's hand-off file, not through the chat window. Limits: needs the Pro awake with the app open; replies are read as images, so long text is not captured exactly; messages go out under the owner's identity. Whether the vendor's terms allow driving the consumer app this way was not checked. |
| Host-specific checks on the owner's machines, 2026-12-19 | The assistant's existing SSH key on the always-on machine was restricted to a fixed list of verbs with the owner's approval (`m0/air/`: six monitoring verbs, plus `captions` and `audio` added the same day inside a sandbox), and both the read and the write path were then confirmed from the assistant's real logins in the host's sshd log. Details (addresses, fingerprints, permission findings) are in `private/HOST_LOG.md`, not published. |

| Muse's acceptance of relay, 2026-12-19 14:16 PST | The first rules message (typed ~12:50) never reached Muse; it was typed again at ~14:14 once the app could send (`m0/air/muse-relay-rules-v1.md`). The host's call log then shows from Muse's key: `digest` exit 0; `submit` twice with the same external id, both exit 0, one task (`duplicate: true` on the second, as Muse reported); `worker-next` refused, exit 1. Muse says it stored the rules in long-term memory (its statement, not checked). The worker on the Pro then ran the stand-in for that task and Muse read the digest back as "reported — the executor says so, nobody checked". |
| First real round trip, 2026-12-19 14:19–14:21 PST | Owner signed the `claude` CLI in on the Pro. The worker's config gained a `claude` executor: `claude -p --output-format json --model sonnet --restricted --tools "" --strict-mcp-config` (no tools, no MCP servers, user settings ignored; a probe run answered that nothing about the owner's machines was in its context — its own statement). Muse filed a `scratch` question at the lead's request; the ledger routed it to `claude`; the worker leased it, Claude Code answered in three sentences, the task is *done*, label `reported`; event log intact (12 events); trading service health and pid unchanged. The run used the plan login (no API key in the environment); the usage figure in the CLI's output is an estimate, not a charge (inference). |

| Project list and read-only view, 2026-12-19 ~15:00 PST | The owner asked the lead to derive the project list from what is on the Pro. Thirteen projects are configured on the control host (ids and aliases are in `private/`, since some are unpublished work); the assistant was given the ids. Worker change: if its own config names a repository for the task's project, the executor starts in a throwaway copy of the last commit (tracked files only, links removed) — 3 new tests, 32 pass. Probe with the real CLI (`--restricted --tools "Read,Grep,Glob"`): files inside the copy readable, a canary file outside it and `/etc/hosts` refused. Then end to end: the assistant filed a question about this repository's README, the answer (5 table rows, first words of each) matched the file, the copy was removed afterwards, event log intact (16 events), trading service unchanged. At first only six public repositories had a folder; after the owner's go-ahead five private ones were added. Their committed files were scanned for secret-like names and key-like strings first (none; five hits in one repository were product ids that happen to begin with `sk-`). One of them carries 2.8 GB of images, so the copy now reads git's object store directly and leaves out media, archives, links and files over 1 MB, listing what it left out in `RELAY_VIEW.txt` (3 GB → 14 MB, under a second). An owner-filed question on a private project was answered correctly from the copy (two facts, both checked against the files). Codex CLI updated 0.38.0 → 0.179.0 at the owner's request; it reads its config and reports a ChatGPT login. |
| Worker on a timer, 2026-12-19 16:40–16:47 PST | The owner chose automatic. `relay.worker --scheduled` added: one task per start, a lock against overlap, a required daily limit counted when a task is handed over, a stop file checked before the control host is contacted, run folders pruned (5 new tests, 37 pass on 3.9 and 3.12). Installed on the Pro with `m1/deploy/install-worker.sh` as a per-user launchd agent, 60 s interval, from its own copy of the code. Usage credits read as off (spent 0). Checks: an owner-filed question was fetched 50 s after filing with no one starting anything and answered correctly from the copy (`view: tree`, Sonnet, no denied tool calls); with the stop file present the control host's call log shows no fetch for two intervals, and fetching resumed after removing it; a question filed by Muse (new external id) was fetched 53 s later and answered `docs/architecture.svg`, which is the path in the README; event log intact (28 events); trading service healthy, same pid. Not checked: behaviour across sleep or network loss, or actually reaching the limit outside the tests. |
| Memory in use, 2026-12-19 17:10–17:25 PST | The owner asked for the memory system next. Added (D37; 8 new tests, 45 pass on 3.9 and 3.12): `recent` in the brief (the project's last three finished tasks, quoted); routing by a confirmed global rule with keywords and a project as its effect; `remember` for the assistant (verbatim proposal, no keywords, no effect, daily limit); `mem-confirm --keywords --effect`, `mem-show`, `mem-add --source`; proposals listed in the owner's digest and counted in the assistant's; a `context_pack` event per lease. Deployed to the control host (code hash matches; the outer gate allows the one new verb; key file unchanged at 3 lines). Checks on the real path with one self-test item the lead activated and then retired: the executor answered with a string that exists only in that item; a follow-up ("reverse the digits in the previous answer") came back right, which needs `recent`; the lease's event lists the item and three earlier tasks. The assistant was given two more rules (`m0/air/muse-relay-rules-v2.md`), called `remember` once (returned `proposed`), and read the waiting count back; its test proposal was retired. Sixteen items drafted from the owner's brief, his global notes and this session (exact quotes, sources named; the list is in `private/`) were added as proposals. Event log intact (59 events); trading service healthy, same pid. Not checked: any of the sixteen in effect; search quality beyond a handful of items; a routing rule on the real host (tests only). |
| Sixteen items confirmed; write mode, notes and the importer, 2026-12-19 18:05–18:30 PST | The owner said to activate all sixteen and to make the executor able to change code, with parallel sub-agents on Opus 5.5. All sixteen confirmed on the control host; an English question then came back in Chinese and its lease lists ten global rules. Four sub-agents worked in separate worktrees; the lead read each diff, re-ran the suites and merged three so far (91 tests in `m1`, 21 for the outer gate, on 3.9 and 3.12): write mode (`relay/workspace.py`, D38), `note` plus a session hook script (not registered), and the memory importer (42 proposals available from mapped projects, 17 files held back by its screen, counts only, nothing imported). The lead probed the real CLI first: with `--restricted --tools Read,Grep,Glob,Edit,Write --permission-mode acceptEdits` it edited and created files in its folder and was denied a read and a write outside it. Deployed (code hash matches on the control host; outer gate allows the worker's `note`; config gained a `claude-write` executor and the words that route to it; worker reinstalled). Real check: a request to add one docstring was routed to `claude-write`, fetched by the timer, and produced branch `relay/t-f25e7129` with one parent (the copied commit), machine identity, a one-line diff; the checkout's status, HEAD and current branch were the same before and after; the report began with the worker's observed block. Not checked: a hostile executor on the real path; the hook; the confinement layer (its sub-agent was still working). |
| Confinement and checks, 2026-12-19 18:35–18:45 PST | The fourth sub-agent delivered `relay/confine.py` (a default-deny macOS sandbox profile; 23 tests; measurements with both CLIs in `research/notes/08`: reads and writes outside the workspace, loopback and other processes' arguments blocked; a process-info hole found and closed; network cannot be limited by host name). The lead merged it and wired `run_confined_checks` into write mode (8 tests; 122 pass on 3.9 and 3.12, and 93 pass with 29 skipped when the suite itself runs confined). Real path, this repository, check = its own test suite: (1) a docstring change: branch made, `checks: passed (exit 0; confined, no network, 15.3s)`, task done; (2) a request to remove lower-casing from a text helper: branch made, `checks: FAILED (exit 1; …); the same check passes on the base commit`, task failed, branch kept (the check's output shows one failing test of 122). Checkout status and HEAD unchanged both times. The first attempt at (2) was routed to the read-only executor because its verb was not on the keyword list; the executor said so; the list was extended on the control host. Test branches from (1) and (2) were deleted afterwards; the earlier `relay/t-f25e7129` is kept as a sample. Not checked: any other project's check; Claude Code or Codex confined as part of relay. |
| Second reader, 2026-12-19 19:00–19:20 PST | The owner allowed code from his private repositories to go to the second vendor for review. Added `relay/review.py`, `--reviewed-by`/`--verdict` on the worker's report, the `reviewed` label and a `review` event (10 tests; 132 pass on 3.9 and 3.12). By hand first: Codex CLI 0.179.0 inside the sandbox (read-only copy, port 443 and DNS only, its own sign-in file readable, prompt on standard input, answer written to a file in its private temp folder) reviewed the sample branch in 6 s and answered `approve` in Chinese, as the owner's rule in the request says. Then the real path: a docstring request → branch → `checks: passed` → `review: approve (by codex…)` → task `done`, label `reviewed`, review event recorded; checkout status and HEAD unchanged; event log intact (106 events). Not checked: a review with concerns on the real path; whether a reviewer can be talked round by text in a diff; review of a private repository (config allows it; none was run). The assistant was given rules 8 and 9 (`m0/air/muse-relay-rules-v3.md`) in its main chat at 20:14 and read the task back in the asked order: branch and that nothing was pushed or merged, the check line, the review line with the reviewer's reasons, and that `reviewed` is an opinion. |
| Loop and memory import, 2026-12-19 20:20–21:35 PST | The owner asked for both at once. A sub-agent (Opus 5.5) built the rounds loop in its own worktree (15 tests; 147 pass on 3.9 and 3.12); the lead read the diff and merged it. Memory import: the lead read all 42 importable memory files and filed 27 as proposals (15 left out: session operations, an authority grant, stale or conflicting profile facts, a duplicate, production recipes, an unrelated fact; reasons in the private host log); none is active. Real path, `max_rounds` 2: a request to remove lower-casing from a text helper → round 1 `checks: failed` (one test) → round 2 got the check's output as feedback, kept the change and lower-cased inside the one caller that needed it → `checks: passed` → Codex `concerns` (the second edit went beyond the request) → stopped at the round limit; task done, label `reported`; branch had two commits (round 2 on round 1 on the base); checkout unchanged; the day's count went up by two. The executor itself flagged one more case-sensitive caller that neither the check nor the reviewer caught. Branch deleted afterwards. Not checked: more than two rounds; whether feedback can steer the executor beyond the request. |
| Session hook, 2026-12-19 21:40 PST | The owner said to install it. The script was run by hand first (a session inside a configured project was noted; one outside and garbage input sent nothing; exit 0 each time). Added as the only `SessionEnd` hook in the worker machine's user settings (backup kept; every other key unchanged; checked with `jq`). One real Claude Code session in this repository then ended and was noted on the control host within seconds, with no text. The assistant was given rule 10 (`elsewhere`: a session ended, which says nothing about whether the work is done or right) and read back two notes for `relay`. One of the two is the hand test's made-up session; it leaves the digest after 7 days. Not checked: sessions closed by the desktop app rather than ending normally; a relay executor run (they start with user settings ignored, in a folder that is not a configured project). |
| Toward the owner's end-to-end loop, 2026-12-19 21:55–22:50 PST | The owner asked to carry out five items in order, implemented and verified. Three sub-agents (Opus 5.5) worked in parallel; the lead reviewed and merged each (215 tests on 3.9 and 3.12). (1) `relay/notify.py`, relay's own Telegram bot (pairing to one chat and user, signed buttons, plain-text messages, restricted projects reduced to ids, run in `deploy/notify.sb`): installed on the control host, not started — it waits for the owner's bot token; nothing has touched the real Telegram API. (2) `submit --kind change|question|research` with `kind_executors` (the control host's ledger was migrated in place after a backup). (3) Checks for the other ten projects: dependencies shown read-only in the copy (`deps`), measured passing on each project's HEAD inside the sandbox, offline (suites from 0.1 s to about 100 s; a few tests that need loopback, live prices or committed images are left out per project). (4) Answers cross-read by the second vendor's agent. (5) Research by the second vendor's agent inside the sandbox with its web search (`run_confined`). Real path: a question about this repository was answered right and the reviewer raised a fair concern about one over-broad sentence (label stayed `reported`); a research question came back with the right date and an official link; a change in a private project went change → check passed (19 tests, 0.9 s) → `approve` → label `reviewed`, that checkout untouched, branch deleted afterwards. Rule 11 for the assistant (`m0/air/muse-relay-rules-v5.md`) was typed into its main chat but drew no answer and no call within four minutes; delivery is not confirmed. |

| The owner's phone in the loop, 2026-12-20 08:06–09:25 PST | The owner put the bot token on the control host himself (checked by mode and shape only, never read) and paired his private chat (the first code expired unused after 10 minutes; a second one paired at 08:54; the two stale `/start` messages it found queued counted as wrong attempts, as designed). The six results already in his inbox went out at once and were acknowledged. Then three requests typed by the lead into the assistant's main chat, each labelled: (1) a change to this repository, filed with `--kind change` (so rule 11 did arrive) → `claude-write` → local branch → Codex `approve` → label `reviewed`, read back by the assistant and pushed to the phone; (2) a release-notes publication, filed without a kind → `publish`, tier R2 above the cap → a decision with approve/reject buttons on the phone → the owner pressed approve at 09:19 → the task became a hand-off; (3) `remember` → a proposal with Confirm/Retire on the phone → the owner confirmed it (now active: delete test branches after use, which was then done). The change's check reported `FAILED … also fails on the base commit`: one notifier test applied a sandbox without first checking it could, which fails when the suite itself runs confined; it now skips like the others (215 pass on 3.9 and 3.12, and with 75 skipped when run confined). At the owner's request the bot's messages, buttons and replies are now in Chinese (state names keep the English word in brackets); deployed to the control host, code hash matches; trading service healthy throughout. |
| The assistant passing on an approval, and ChatGPT projects, 2026-12-20 10:49–11:50 PST | The owner told the assistant himself to approve test decision `t-37bb75be` (R2, scratch): the question shows `answered_by: owner via muse`, the event carries his words verbatim, the task became a hand-off, and one audit record went to his phone; the hand-off was then closed. He then asked why the assistant knew only his coding projects. Cause: projects came only from relay's config (13 repositories on the Pro) and memory only from Claude Code's files and `mem-add`; nothing read ChatGPT, and the assistant had no way to list projects. Fix (D44): `home: chatgpt`, `excluded_executors` and a `projects` verb (241 tests pass on 3.9 and 3.12; 75 skip when run confined; the outer gate's 21 pass). The lead read the owner's ChatGPT sidebar and memory summary once in his own browser (no message sent) and registered 35 personal projects (`gpt-…`); two about his employment and the employer sections of the summary were left out; five non-work facts were added and confirmed (no amounts). A test question filed through the installed gate, naming the project only by a speech-to-text alias, routed to `gpt-parenting` once the owner's side named it (the text also said "relay", so it was first ambiguous, as designed) and was answered from the imported memory, saying it could not see ChatGPT. Trading service healthy throughout. |
| ChatGPT sync, 2026-12-20 12:00–12:20 PST | `tools/sync_chatgpt.py` (D45, 11 tests; 252 pass on 3.9 and 3.12). Seeded its state with the 35 registered projects and the facts added by hand. A fresh read-only pass over the owner's ChatGPT (39 names, 9 sections) planned no new projects, screened 3 projects and 5 sections (four on his employment, one finance section kept at a coarser level by hand), dropped one sentence with an amount, and replaced 3 facts and added 1; applied on the control host; a second run planned nothing. A test project added through the tool appeared to the assistant and was then reverted. The owner then approved the weekly run: a desktop-app scheduled task (`chatgpt-relay-sync`, Sundays 09:00 local, Auto mode) that reads ChatGPT read-only, dry-runs, stops on a refused plan, a work project or credential-like text, then applies and reports. Created; first run due 2026-12-27, not yet observed. |
| Results reach the assistant, 2026-12-21 | The owner noticed the assistant never mentioned finished work. Cause: results went only to the filer and the owner, and no rule told the assistant to read its inbox (9 results sat unread). D46: `copy_results` per principal, `filed_by` and quoted request/summary in inbox entries (8 tests; 260 pass on 3.9 and 3.12). Deployed on the control host with `copy_results` on for the assistant. Check: a selftest filed by the owner from the command line was run by the Pro worker and appeared in the assistant's inbox with `filed_by: owner`; the owner's copy was acknowledged by the notifier as before. Rule 14 sent to the assistant; afterwards all 12 of its messages were acknowledged. While sending, an earlier suggested reply in the same chat, on an unrelated personal errand, was also sent and the assistant started it; whether my input sent it is not certain. Not checked: the assistant's report on the owner's next real conversation. Found later that day in the gate log: the assistant has polled `digest` every half hour since 2026-12-20, unattended and overnight; whether it tells the owner anything from a poll is not known. |
| The assistant reads results on its own timer, 2026-12-21 23:18–23:47 PST | The owner gave the assistant rule 15 himself (draft in `m0/air/muse-relay-rules-v9.md`): read the inbox at each half-hourly poll, report unprompted, stay quiet 23:00–08:00. A selftest filed at 23:18 finished at 23:19; at 23:46 the assistant, with no one prompting it, called `digest` and then `inbox` for the first time from a poll, and left the message unacknowledged, which fits the quiet hours. Not yet observed: the report itself, expected after 08:00. |
| Why the owner was not told, and D47, 2026-12-22 | The selftest result of the night before was acknowledged at 03:14 by an off-schedule run of the assistant (`inbox`, `digest`, `projects`, `ack` within 11 seconds), during the quiet hours; every poll after 08:00 found an empty inbox. Fixed in the ledger (D47; 5 tests, 265 pass on 3.9 and 3.12), deployed 22:58. A second selftest was filed at 22:58; after 23:00 the inbox on the host returned no messages and one held, and an acknowledgement was refused. Not yet observed: the morning report. |
| Accept and redo, D48, 2026-12-23 | `feedback <task> accept\|redo` in the engine, both gates and the owner's command line; ledger gained `tasks.redo_of` and `tasks.verdict`. 291 tests on 3.9 and 3.12, outer gate tests pass. On the hosts: a real write task (`t-3d6c98ff`) was sent back with a remark from the owner's command line; the redo (`t-752fe4d7`) continued its branch, kept the first line, added the second, passed the check and the second agent's review, and was accepted. Through the assistant's gate only the refusals were exercised, so as not to put words in the owner's mouth in the ledger. Rule 16 was typed into the assistant's app but still showed "Still sending" minutes later, so its delivery is not confirmed; the `note` of `inbox` tells the assistant the same thing with each new result. Not seen yet: the assistant passing on a real verdict |
| Progress cards and questions, D49 and D50, 2026-12-23 | `relay/progress.py`, `relay/ask.py`, verbs `progress` (assistant) and `card` (worker). 330 tests on 3.9 and 3.12, 21 on the outer gate. Deployed. Live: one card written from this project's own sessions; a test task stopped with a question, was answered on the command line by the lead (labelled as a test, its memory item retired) and finished; the reviewer raised concerns about wording. The same evening the assistant read this project's card (20:41, in the gate's log) and told the owner goal, state, what waits on him and next steps in plain words; the lead compared its reply with the card and it matched. Its first try was refused by its own local helper, whose list of allowed commands lacked `progress`; the owner agreed to that one addition. The worker also rewrote the card on its own schedule twice (17:13, 19:15). **Not seen yet:** the assistant putting a question to the owner and passing on his answer. Only this project is opted in |
| Whole histories as memory, D52, 2026-12-24 | 12 projects read on the worker machine (about 5.5 million characters), 158 facts and decisions stored after the lead read them; two were cut or reworded first. Read back through the assistant's gate; the assistant itself has not been seen using them. Found on the way: passwords inside connection addresses passed the redaction (fixed; nothing stored held one) and cards had no work screen (added). 345 tests on 3.9 and 3.12. ChatGPT conversations: waiting for the owner's export |

Not verified: research answers being cross-read; review quality; checks for projects with installed dependencies; the sandbox
on the control host's macOS; a hostile write executor (stand-ins only); anything imported from an agent's memory; Codex as an executor; the hand-off path with a real chat product;
memory retrieval once there are many items; the timer over days (sleep, network loss, reaching the daily limit in real
use); whether Muse keeps the rules across sessions.

## 6. Open items

**Waiting on the owner** — five decisions (`EXECUTIVE_SUMMARY.md`, `docs/DECISIONS.md` H1–H5): compute and
data for real experiments; execution off the Air with GitHub carrying branches and checks; subscription
posture and a written question to the vendor; Muse and Telegram roles, and restricting Muse's existing SSH key
on the Air; ambition and the build-or-stop rule.

**Preconditions that are the owner's to make** (`docs/SECURITY.md` §4.1): restrict Muse's SSH key; tailnet
policy by device; `relay` account; usage credits off; training toggles off.

**To verify hands-on** — twelve tests in `docs/INTEGRATIONS.md` §10. The ones that could change the design
again: driving vendor cloud sessions unattended from a daemon; Muse capture by voice and unattended polling;
the hand-off transport for ChatGPT; triage on twenty real ideas; review on real artifacts.

**Known thin spots** — `docs/CRITICAL_REVIEW.md` §2.2.

## 7. Next steps

**Next (2026-12-23):** the owner uses the card and a real question through the assistant; then more projects, one by one, on his word; then the rest of D51 (a field for the assistant's additions, one report over several tasks) and levels of urgency.

**Open right now**
1. Decided 2026-12-19: the owner allowed the executor to read the committed files of his private repositories
   too (he was told the answers travel back through the assistant's vendor). Eleven projects now have a folder;
   two (one that is not a git repository, and `scratch`) get text answers with no files.
2. Checked 2026-12-19 through the desktop app's usage reading: usage credits (pay-as-you-go overage) are off
   and nothing has been spent, so a run past the plan's limit fails instead of costing money. Executors stay on
   Sonnet. If the owner ever turns credits on, revisit the daily limit first.
3. Decided 2026-12-19: the owner chose automatic. The worker runs on the Pro as a launchd agent, one start a
   minute, 20 tasks a day at most; it does not run while the Pro sleeps. A task that waits past the limit stays
   `ready` with nothing telling the owner why (the worker has no way to say so to the control host yet).
4. Codex as an executor: the CLI is updated (0.179.0, signed in), but its read-only sandbox can still read
   files outside the project; since 2026-12-19 it runs inside relay's own sandbox instead, as reviewer and for research.
5. Writing tasks: a local branch (D38) plus a confined check (D39; all eleven projects with a folder have one). A second agent's review is wired in (D40; Codex, confined, read-only).
   A retry loop is wired in (D41; two rounds on the Pro). A redo on the owner's word continues the branch (D48). Not done: pull requests. Routing to the write executor is by keyword and misses: a request
   worded with a verb that was not on the list went to the read-only executor, which said it could not edit.
6. Done 2026-12-19 on the owner's word: the session hook is registered (`SessionEnd`, no message text sent).
   Sending the last message's first 300 characters stays off unless he asks.

**Memory, not built yet:** expiry dates and superseding links; a sensitivity label; the vault under version
control and backed up off the control host; a model that proposes items from results; a way to confirm without
SSH; golden queries for retrieval.

**Then:** count twenty real captures; then the review
layer, relay's own notification channel, cloud sessions.

**Still only the owner's:** H1 (compute, data, work material), H3 (the written question to the vendor).

**Published:** on 2026-12-19 the owner chose to publish; the repository is public on GitHub (MIT). Anything
host-specific stays in `private/` and the other paths listed in `.gitignore`; scan staged changes for
addresses, fingerprints, home paths and names before every push. The README picture is `docs/architecture.svg`,
generated by `m0/scripts/architecture_svg.py`.

## 8. How agents were used

| Role | Count | Notes |
|---|---|---|
| Research | 7 | Independent; each wrote a labelled note |
| Implementation | 4 | One spike each (the fourth built cases only); the lead re-ran every result |
| Independent review of the design | 2 | Not shown the lead's self-critique; both rejected the first draft |
| Blind reviewers in the catch-rate test | 6 | Never saw the answer key |
| Lead | 1 | Read sources, synthesised, wrote all documents, decided disagreements, revised after review |
