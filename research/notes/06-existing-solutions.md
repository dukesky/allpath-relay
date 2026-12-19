# 06 — Existing solutions: build-vs-buy and competitive analysis

Research date: 2026-12-18. All URLs accessed 2026-12-18 unless noted. GitHub metadata (stars, license, last push, open issues+PRs) was read from the GitHub REST API on that date; star counts are a noisy popularity signal, not a quality signal.

## How to read the evidence labels

| Label | Meaning |
|---|---|
| **C** — CONFIRMED | Read in a primary source this session (official docs, repo README/LICENSE, GitHub API, HN API). Reference given. |
| **V** — VENDOR-REPORTED | The vendor's or project's own claim (README marketing, blog), read this session but not independently checked. |
| **R** — COMMUNITY-REPORTED | Press, blogs, forum posts, or search-result summaries. Not opened or not independently checked. |
| **U** — UNVERIFIED | From background knowledge or inference; not checked this session. Treat as a lead, not a fact. |

Capabilities referenced throughout:

1. **Memory** — unified, owned long-term memory shared across vendors' assistants, scoped by project/domain.
2. **Backlog → autonomous execution** — phone-captured ideas become tasks that background agents execute with verify→critique→improve loops.
3. **Decision queue + digest** — one human decision queue and one daily digest across all agents.
4. **Usage-aware scheduling** — turn unused flat-rate capacity into work without violating terms or incurring charges.
5. **Guarded self-improvement** — the system maintains and improves itself under guardrails.

---

## 1. Executive summary

- **Roughly 70–80% of the need is already covered by combining existing pieces**, and the largest single piece is the coding agent's own vendor-native feature set. During 2026 Claude Code absorbed most of what third-party orchestrators did: background sessions with a supervisor and a "needs input" view, phone-driven sessions on your own machine with per-session worktrees, local and cloud scheduled tasks, goal-seeking loops, and cross-session messaging [1][2][3][4][5][6] (C).
- **The orchestrator-UI category is commoditized and commercially weak.** Vibe Kanban's company closed ("couldn't find a business model") [20][21] (C); Crystal was deprecated [34] (C); Roo Code and several others are archived (C, GitHub API). Do not build a kanban, a session manager, a mobile remote, or a worktree runner.
- **The memory-server category is saturated.** At least eight credible open-source MCP memory servers exist (basic-memory, mem0, Supermemory, MemPalace, claude-mem, Graphiti, Letta, Honcho). The unsolved part is not the engine; it is *policy* (scoping, provenance, curation) and the fact that **ChatGPT's consumer product is the weak link** for a shared memory [47] (C).
- **Capability 4 (usage-aware scheduling) is the only capability with no mature existing solution.** What exists is a handful of hobby projects with 13–850 stars [37][38][39][40][41] (C). It is also the capability with the highest policy risk: Anthropic changed its rules on programmatic subscription use at least five times in 2026 [7][8][9][10][11] (C/R).
- **Vendor churn in 2026 was extreme**: Jules is being shut down on 2026-12-31 [52] (C); Cursor was acquired and renamed Grok Build [53][54] (C for the docs rename, R for deal details); ChatGPT Pulse and Claude Dispatch were retired [57][60] (R); the Manus–Meta deal was reportedly unwound [66] (R). This argues for thin glue over deep integration, and for keeping all state in plain files you own.
- **Recommendation**: build a small glue layer (four components, section 9), not a platform. Position it as "relay/glue for the agents you already pay for", not as an "AI OS".

---

## 2. Vendor-native features and platform risk (Question 3)

This comes first because it determines what is worth building.

### 2.1 Anthropic — Claude Code and Claude apps

| Feature | What it does | Relevance | Evidence |
|---|---|---|---|
| Agent view (`claude agents`, `claude --bg`) | Dispatches background sessions run by a separate supervisor process; rows grouped by state with **"Needs input"** at the top; reply from a peek panel; sessions run in isolated worktrees under `.claude/worktrees/`; state persists across restarts. Research preview. "Each session uses your subscription quota independently." | Covers most of (2) and the Claude-only part of (3). | C [1] |
| Remote Control, server mode (`claude remote-control --spawn worktree --capacity N`) | Start and steer sessions on **your own machine** from the phone app or claude.ai/code. Outbound HTTPS only, no inbound ports. Pro/Max/Ultra supported; API keys not supported. Machine and process must stay up; server gives up after ~10 min of network outage. Mobile push for permission prompts and questions. Transcripts are stored on Anthropic servers while connected. | Phone → agent on the always-on Mac without any custom relay. | C [2] |
| Desktop scheduled tasks (local) | New session on a schedule with local file access. Only fires while the app is open and the computer is awake. One catch-up run for the most recent missed time within 7 days, older misses discarded. Per-task permission mode; optional worktree. Prompt stored at `~/.claude/scheduled-tasks/<name>/SKILL.md`. | Local cron for agents with sane missed-run semantics. | C [3] |
| Cloud scheduled tasks (formerly "routines") | Prompt + repos + connectors run on Anthropic infrastructure on a schedule, API call, or GitHub event. Minimum interval 1 hour. Research preview. "Scheduled tasks draw down subscription usage the same way interactive sessions do." When the plan limit is hit, runs are rejected unless metered usage credits are enabled. | Works when the Mac is off; fresh clone only (no local state). **Not usage-aware.** | C [4] |
| `/loop`, `CronCreate`, `/goal`, channels | Session-scoped recurring prompts (min 1 minute, 30-day expiry, jitter, no catch-up); `/goal` keeps working until a completion condition is met; channels push CI/chat/monitoring events into a session. | Verify→improve loops and event-driven wakeups without a custom harness. | C [5][6] |
| Agent teams, dynamic workflows, cross-session messaging | Multiple coordinated sessions; scripted subagent fan-out; sessions can list and message each other across machines/cloud. | Multi-agent coordination is native. | C [6] |
| Auto memory + CLAUDE.md/AGENTS.md | Notes Claude writes itself, stored per repository at `~/.claude/projects/<project>/memory/`, first 200 lines / 25 KB of `MEMORY.md` loaded per session; location configurable via `autoMemoryDirectory`. Reads `AGENTS.md`. | Per-repo, machine-local. **Not** cross-project, not cross-vendor. | C [12] |
| Chat/Cowork memory | Memory shared between Claude chat and Cowork since 2026-08-25; **Claude Code's memory stays separate**. Memory import from other assistants is a manual copy-paste flow, one-way. | Even inside one vendor, memory is not unified. | R [58][59] |
| Status line `rate_limits` | Status-line scripts receive `rate_limits.five_hour.used_percentage`, `.resets_at`, and the `seven_day` equivalents. Only for Pro/Max/Ultra subscribers, only after the first API response in a session. | The only **documented** machine-readable source of subscription headroom. | C [13] |
| Self-hosted environments | Run "cloud" sessions on your own runners. **Team and Enterprise only**, public beta. | Not available on an individual plan; Remote Control is the individual path. | C [14] |

Additional observation (C by direct observation in this research session, not exercised): the Claude desktop app exposes session-management tools (list/start/message sessions, read usage) and scheduled-task tools to the agent itself, and ships bundled `loop`, `schedule` and code-review skills. The agent can therefore orchestrate sibling sessions natively.

### 2.2 Anthropic's subscription policy — the critical constraint for capability 4

Timeline (dates per sources):

| Date | Event | Evidence |
|---|---|---|
| 2026-02 | Legal docs clarified that subscription OAuth is for Claude Code and native Anthropic apps; third-party harnesses not allowed. | R [9] |
| 2026-04-04 | Subscription limits stopped covering third-party harnesses such as OpenClaw; "extra usage" billing instead. HN thread: 1,099 points, 827 comments. | R [10], C for HN counts [73] |
| 2026-05-13 | Announced: from 2026-06-15, Agent SDK, `claude -p`, and third-party apps would draw from a separate monthly "Agent SDK credit" (Pro $20, Max 5x $100, Max 20x $200), billed at API rates. | R [11] |
| 2026-06-15 | **Paused.** "Claude Agent SDK, `claude -p`, and third-party app usage still draw from your subscription limits." | C [7] |
| 2026-10-07 | Max/Ultra/Team plans include monthly API credits usable with an API key from a linked Console organization. When signed in with the plan, "the Claude Agent SDK and `claude -p` still draw from your subscription limits." | C [7] |

Current state of the written rules (C):

- Consumer Terms (effective 2025-10-08) prohibit accessing the services "through automated or non-human means, whether through a bot, script, or otherwise", **except** via an API key "or where we otherwise explicitly permit it" [15].
- The Claude Code legal page states that OAuth authentication "is designed to support ordinary use of Claude Code and other native Anthropic applications", that "Advertised usage limits for Pro, Max, and Ultra plans assume ordinary, individual usage of Claude Code and the Agent SDK", that developers may not "route requests through Free, Pro, Max, or Ultra plan credentials on behalf of their users", and that the Claude Code binary must not be modified. It explicitly does not prevent "an end user from signing in to the unmodified Claude Code binary with their own Claude subscription". Anthropic "may [enforce] without prior notice" [8].

Interpretation (analysis, not legal advice):

- **Clearly inside the lines**: one person running the unmodified `claude` binary on their own machine, using documented features (`claude -p`, `--bg`, scheduled tasks, `/loop`, Remote Control), signed in with their own plan.
- **Gray**: what "ordinary, individual usage" means when a scheduler deliberately drains remaining weekly quota every night. There is no published bright line. Tricks such as sending a throwaway prompt at 07:00 to shift the 5-hour window [38], or polling the undocumented `api.anthropic.com/api/oauth/usage` endpoint with the stored OAuth token [38], are not documented features and should be treated as risky.
- **Outside the lines**: using the subscription OAuth token in any other harness (OpenClaw, Hermes "Claude subscription" providers, custom SDK clients for other people), or distributing software that intermediates other users' subscription credentials.
- **Design consequence**: a scheduler must drive only the vendor's own binary through documented entry points, read headroom only from documented signals (status-line `rate_limits`, the agent's own limit errors, local logs), default to conservative caps well below 100%, and be provider-agnostic so that a policy change degrades it rather than breaks it.

### 2.3 OpenAI — Codex and ChatGPT

| Feature | Notes | Evidence |
|---|---|---|
| Codex cloud | Cloud tasks with their own workspace that "can keep working while your computer is asleep"; started from web, desktop, mobile; GitHub/GitLab repos; Slack integration. Plans and limits not stated on the page. | C [48] |
| Scheduled tasks ("automations") | Desktop tasks run locally (machine on, app running) in the project or a background worktree; web tasks have no local folder; Team Tasks run in the cloud. Time-based (RRULE) and app-event triggers (Gmail, Slack, GitHub). "The Scheduled view acts as your inbox." | C [49] |
| Codex memories | A "Memories" page exists in the Codex docs navigation; contents not read (URL 404 at the guessed path). | U |
| ChatGPT memory | Saved memories + chat history reference; **project-only memory** option since 2025-08. | R [57] |
| ChatGPT scheduled tasks | Replaced Pulse (retired mid-2026). Tasks created inside a project cannot access project files. | R [57] |
| Custom MCP in ChatGPT | "Full MCP support" (read and write tools) is documented for **Business and Enterprise/Edu** on **web only**. Plus/Pro availability was not confirmed. | C [47]; Plus/Pro status U |
| Linear / Slack delegation | Assign an issue to Codex → cloud task. | R [63] |

### 2.4 Google, Cursor, GitHub, Linear

| Vendor | State on 2026-12-18 | Evidence |
|---|---|---|
| Google Jules | Read-only since 2026-11-11; **shut down 2026-12-31**. Had scheduled tasks, suggested tasks, memory, MCP. Capabilities reportedly being folded into Antigravity. | C [52]; successor detail R [55] |
| Cursor → Grok Build | Docs now redirect to `docs.grok.com` and describe "Grok Build Automations": cloud agents triggered by schedule, GitHub/GitLab/Bitbucket, Slack, webhook, Linear, Sentry, PagerDuty; per-automation `MEMORIES.md`; "billed based on cloud agent usage". Acquisition by SpaceX (~$60B, closed 2026-08-14) and rename on 2026-11-30 per press. | C for docs [53]; R for deal [54] |
| GitHub Agent HQ | "Mission control" across GitHub.com, VS Code, CLI, mobile; Claude and Codex as assignable agents in public preview (Copilot Pro+/Enterprise) since 2026-02. | R [56] |
| Linear | Agents are assignable workspace members; a Linear cloud coding agent (Claude Code or Codex) launched 2026-06; inbox notification when an agent needs input. | R [63] |

### 2.5 Platform-risk assessment

| Capability | Risk that vendors make custom work redundant in 6–12 months | Reasoning |
|---|---|---|
| (2) Backlog → autonomous execution | **Already happened** for a single-vendor setup. | Background sessions, phone dispatch, schedules, goal loops are native [1][2][3][4][5]. Only the *cross-project backlog* and *capture → triage* remain. |
| (3) Decision queue + digest | **High** within one vendor, **low** across vendors. | Each vendor has its own "needs input" inbox (agent view, Codex Scheduled view, Linear inbox, GitHub mission control). Nobody aggregates across them for an individual. |
| (1) Cross-vendor memory | **Low** from vendors, **high** from open source. | Vendors gain from memory lock-in; Anthropic's import tool is one-way and manual [59]. But the open-source field is crowded. |
| (4) Usage-aware scheduling | **Medium** absorption risk; **high** policy risk. | Vendors have little incentive to help users consume 100% of a flat-rate plan. A feature request for rate-limit-aware scheduling exists on the Claude Code tracker [42] (R). The bigger risk is a policy change, as on 2026-04-04. |
| (5) Guarded self-improvement | **Low–medium.** | Skill-learning and "dreaming" exist (Hermes, Letta Code), but guardrail policy is inherently personal. |

Honest conclusion: anything that looks like "an orchestrator for coding-agent CLIs" will be overtaken by the vendor quickly (the Claude Code docs read this session gate individual features on versions ranging from v2.1.154 to v2.1.340 [2][5], which indicates a very fast release cadence; exact dates per version were not checked). Durable value sits only in the parts vendors will not build: cross-vendor state, cross-project prioritisation, and user-favourable scheduling.

---

## 3. Open-source personal agent platforms and "AI OS" projects (Question 1)

| Project | Problem solved | Worth learning from | Gaps vs (1)–(5) | License | Maintenance / reliability / security |
|---|---|---|---|---|---|
| **OpenClaw** — 396k stars | Self-hosted personal assistant reachable through WhatsApp/Telegram/Slack/Discord/Signal/iMessage; local Gateway control plane; skills, plugins, cron, heartbeats, companion apps. Now stewarded by an independent 501(c)(3) foundation ("OpenAI is a donor, not an owner") [16] (C). | Gateway/control-plane split; DM pairing for unknown senders; treating inbound messages as untrusted. | (1) own memory only; (2) general assistant, not a backlog executor; (3) none as a queue; (4) none; (5) skills. | MIT (C) | **Largest attack surface in the field.** ≥100 published GitHub security advisories, including a high-severity "delegation could skip approval for restricted agents" (2026-11-19) [17] (C). ClawHub skill marketplace malware campaign "ClawHavoc" — 341 malicious of 2,857 audited skills per Koi Security [18] (R); CVE-2026-25253 one-click RCE [18] (R). Open issues about heartbeats: default proactive check runs a full model turn every 30 minutes (#202146), idle heartbeat never skips (#192790), catch-up fires all heartbeats together after downtime (#197404), automation results poisoning session context (#209888) [19] (C, issue titles). 10.5k open issues+PRs. Claude subscription use was the trigger for Anthropic's April 2026 restriction [10] (R). |
| **Hermes Agent** (Nous Research) — 274k stars | "Self-improving" agent: curated memory + user profile, FTS5 session search, autonomous skill creation, built-in cron with delivery to any messaging platform, one gateway process for Telegram/Discord/Slack/WhatsApp/Signal/email, subagents, six terminal backends; imports from OpenClaw/Claude Code/Codex [22] (V). | Agent-curated memory with periodic nudges; skills as the unit of learning (agentskills.io format); cron-with-delivery as the digest mechanism; `--dry-run` migration. | (1) its own memory, not shared with other vendors' assistants; (2) partial — general agent with cron; (3) delivery yes, decision queue no; (4) none; (5) strongest of this group (skills), weak guardrails. | MIT (C, LICENSE file; GitHub SPDX shows NOASSERTION) | 57.7k open issues+PRs (C) — a very heavy backlog. Claude subscription use is "experimental" and unreliable per multiple issue reports (billed as extra usage, or routed to pay-per-token) [23] (R). Open cron issues (silent runs leaving empty sessions, cron runs not loading subdirectory AGENTS.md) [19] (C, titles). |
| **NanoClaw** — 31k stars | Small OpenClaw alternative. | Small codebase, container isolation (U). | Same class of gaps as OpenClaw. | MIT (C) | Features not read this session (U). |
| **OpenHands** — 96k stars | Now "Agent Canvas" (self-hosted control center) + Agent Server + SDK + an Automation Server for schedules/webhooks; integrations with Slack, GitHub, Linear, Notion, Datadog [24] (V). | Separation of agent server, automation server, and UI. | (1) none cross-vendor; (2) yes but bring-your-own-model (API keys); (3) partial; (4) none; (5) none. | MIT (C; enterprise directory terms not checked, U) | Docker-based; heavy for an 8 GB machine (U). Economics assume API billing, not a flat-rate subscription. |
| **goose** — 58k stars | General-purpose agent (desktop + CLI + ACP), 85+ providers, MCP extensions; now under the Agentic AI Foundation at the Linux Foundation [25] (C). | Neutral governance; ACP as the client protocol. | (1) no; (2) partial; (3) no; (4) no; (5) no. | Apache-2.0 (C) | Healthy (608 open issues+PRs). Recipes/scheduler not confirmed this session (U). |
| **Khoj** — 38k stars | Personal research assistant over your documents; automations that email newsletters; many clients including WhatsApp and Obsidian [26] (V). | Scheduled research → inbox as a pattern. | (1) document RAG, not agent memory; (2) no; (3) digest-like emails; (4) no; (5) no. | **AGPL-3.0** (C) | Active. AGPL limits reuse. |
| **Letta / Letta Code** — 26k / 4k stars | Stateful agent harness. Memory blocks; "all context (including memory blocks) is tracked via git" (MemFS), syncable to your own repo; skills; "dreaming" (sleep-time reflection); heartbeats and crons [27] (V). The old `letta` repo now points to `letta-code` [28] (C). | **Git-tracked memory** and scheduled reflection are the two best ideas in this list for capabilities 1 and 5. | (1) its own agents only; (2) partial; (3) no; (4) no; (5) dreaming, self-managed schedules. | Apache-2.0 (C) | Letta Cloud is the default backend; local is opt-in. Uses provider API keys; subscription use not documented. |
| **AnythingLLM** — 69k stars | Private "ChatGPT with your documents" desktop/server app; agent builder; MCP; cron-scheduled tasks [29] (C). | Nothing specific. | Mostly irrelevant to (1)–(5). | MIT (C) | Telemetry on by default (opt-out) [29] (C). |
| **Leon** — 18k stars | Long-running personal assistant project; 2.0 rewrite with its own agent loop and multi-layer memory "is not ready yet" [30] (C). | Nothing yet. | n/a | MIT (C) | Pre-alpha for the agentic version. |
| **Open Interpreter** — 69k stars | **Changed scope**: now a Rust coding agent forked from OpenAI Codex "optimized for low-cost models"; the original Python project lives on as a community fork [31] (C). | Nothing specific. | n/a | Apache-2.0 (C) | The project you remember no longer exists under this name. |
| **Paperclip** — 123k stars (created 2026-03) | "Open-source orchestration for teams of AI agents": org chart, heartbeats, tickets with atomic checkout, goals, budgets with hard stops, approval stages; adapters for Claude Code, Codex, OpenClaw, Hermes, Cursor, Gemini CLI and more; Node 24 + embedded Postgres; recommends Tailscale for remote access [32] (V). | **Atomic task checkout with execution locks**, budgets with warning thresholds and hard stops, explicit approval gates. Its own caveat is instructive: enforcement relies on reported spend and "in-flight work can delay a stop". | (1) "Memory / Knowledge" is roadmap; (2) yes; (3) approvals yes, digest no; (4) budgets in dollars, not subscription headroom; (5) no. | MIT (C) | 6.9k open issues+PRs after nine months (C). The "company of agents" metaphor is far more structure than one person needs. |

Verdict for this group: **none should be adopted as the base.** OpenClaw and Hermes are general-purpose, always-listening assistants whose main value (multi-channel messaging, skill ecosystems) is exactly where their security and reliability problems come from, and both collide with Anthropic's subscription terms when driven by a Claude plan. The operator's own local notes record a prior OpenClaw deployment replaying overdue cron jobs and spamming notifications after restarts — consistent with the open issue themes above.

---

## 4. Orchestrators around coding-agent CLIs (Question 2)

### 4.1 Parallel-session managers and boards

| Project | What it provides | License | Maturity (stars / last push) | Usage-aware? | Decision queue? | Cross-agent memory? |
|---|---|---|---|---|---|---|
| **Vibe Kanban** | Kanban issues → agent workspaces with branch, terminal, dev server; inline diff review; 10+ agents [20] (C). **Sunsetting**: company (bloop) closed, announced 2026-04-10; remote services removed; community-maintained local edition [21] (C). | Apache-2.0 (C) | 29k / 2026-12-05 | No | Review column only | No |
| **Claude Squad** | tmux + worktree multi-session TUI (R). | **AGPL-3.0** (C) | 9.0k / 2026-11-13 | No | No | No |
| **Conductor** | Proprietary macOS app for parallel Claude Code/Codex/Cursor agents in worktrees; free tier, Pro reportedly $50/month (R) [35]. | Proprietary (R) | n/a | No (U) | No (U) | No (U) |
| **Agent Orchestrator** (ex-Composio) | Desktop workspace; one agent/branch/worktree per task; kanban with a **"Needs you"** lane; **mobile alerts when an agent has a question or needs approval**; CI failures and review comments routed back to the owning worker; 44 agents [33] (V). | Apache-2.0 (C) | 16k / 2026-12-19; 2.3k open issues+PRs | No | **Yes** (closest match to capability 3) | No |
| **Happy** | Mobile/desktop/terminal client for Claude, Codex, Grok, Gemini; E2E-encrypted relay; "reuses the subscriptions you already pay for" [36] (V). | MIT (C) | 25k / 2026-12-19 | No | Push notifications | No |
| **Paseo** | Daemon + desktop/mobile/web/CLI; agents in worktrees; voice; agents can launch other agents across providers [36] (V). | Custom/mixed (GitHub: NOASSERTION; README says Apache-2.0) (C) | 28k / 2026-12-19 | No | No | No |
| **HumanLayer** | Now a platform for running Claude Code/Codex/OpenCode/Pi on your own machines with tasks, sessions, plans, reviews synced across desktop, web, and a per-host daemon. The original human-approval SDK is no longer described in the README [36] (C). | Apache-2.0 (C) | 13k / 2026-12-06 | No | Reviews | No |
| **CCManager** | Session manager TUI (U). | MIT (C) | 1.3k / 2026-12-03 | No | No | No |
| **Crystal** | **Deprecated February 2026**, replaced by Nimbalyst [34] (C). | MIT (C) | 3.1k / 2026-02-26 | — | — | — |
| **Sculptor** (Imbue) | Parallel agents in containers (U). | MIT (C) | 289 / 2026-12-18 | No (U) | No (U) | No (U) |
| **opcode**, **claudecodeui**, **HAPI** | GUIs / web / mobile front-ends for Claude Code and others (V, repo descriptions). | **AGPL-3.0** each (C) | 22k / 15k / 5.7k | No | No | No |
| **Omnara** | "Self-hostable alternative to Claude Managed Agents" (V, repo description). | Apache-2.0 (C) | 3.5k | No (U) | U | U |

### 4.2 Heavy multi-agent systems

| Project | What it provides | License | Maturity | Notes |
|---|---|---|---|---|
| **Gas Town** | Mayor (coordinator), polecats (workers with persistent identity), hooks (git-worktree-backed work state that survives crashes), convoys, Witness/Deacon supervisors, Refinery merge queue, **escalations with severity levels routed to a human "Overseer"**, a config-driven **capacity governor** (`scheduler.max_polecats`) that batches dispatch to avoid rate-limit exhaustion, web and TUI dashboards [43] (V). | MIT (C) | 19k / 2026-12-18 | The capacity governor is a concurrency cap; it does not read actual subscription headroom [43] (C). Controversy: default install shipped release formulas that spent users' credits working on Gas Town's own repo; HN thread 253 points [44] (R). Community reports of $200+/month API spend [35] (R). README itself recommends running through "Gas City". |
| **beads** | "Distributed graph issue tracker for AI agents, powered by Dolt": dependency graph, `bd ready`, hash IDs, semantic "memory decay" compaction of closed tasks [45] (V). | MIT (C) | 30k / 2026-12-19; 1.9k open issues+PRs | Dolt is the source of truth; JSONL is only an export; one-way schema migrations; "back up the database … before installing 1.4.0" [45] (C). Heavier and riskier than markdown files for one person. |
| **ruflo** (ex claude-flow) | "Agent meta-harness for Claude Code and Codex": 100+ agents, swarms, vector memory, federation [46] (V). | MIT (C) | 85k / 2026-12-18 | Many performance claims without methodology ("89% routing accuracy", "1.3×–1953×"); agent count inconsistent within the README [46] (C). Treat as marketing-heavy. |
| **Paperclip** | See section 3. | MIT | 123k | Org-chart orchestration. |

### 4.3 Task ledgers and spec/skill frameworks

| Project | What it provides | License | Maturity | Evidence |
|---|---|---|---|---|
| **Backlog.md** | Tasks, plans, decisions, docs as YAML-frontmatter markdown in git; TUI and local web kanban; `--json` CLI for agents; **multi-repo workspaces** with cross-repo views and `--project` filter; agents can ask questions with `backlog task ask`; acceptance criteria gate "Done"; "100% locally with no server, account, or telemetry". MCP was removed in 2.0. | MIT (C) | 7.8k / 2026-12-19 | C [50] |
| **Task Master** | PRD → task breakdown, MCP + CLI (U for features). | Custom "Task Master License" built on MIT text; GitHub SPDX NOASSERTION — read the full text before reuse (C for the header; additional clauses U). | 29k / 2026-12-15 | C [51] |
| **spec-kit**, **OpenSpec**, **BMAD**, **agent-os**, **get-shit-done** | Spec-driven development prompt/skill frameworks. get-shit-done is archived. | MIT / MIT / custom / MIT / MIT (C) | 156k / 77k / 57k / 5.7k / 64k (archived) | Features U |
| **superpowers**, **gstack** | Skill packs for plan → TDD → review → verification discipline. superpowers skills are already loaded in the operator's Claude Code environment (observed). | MIT (C) | 340k / 145k | Features: observed skill list for superpowers; gstack V (repo description) |
| **Ralph-loop harnesses** (`snarktank/ralph`, `frankbria/ralph-claude-code`, `ralph-orchestrator`) | Re-run the agent against a spec until done. | MIT (C) | 22k (stale since 2026-02) / 9.7k / 3.2k | Largely superseded by native `/goal` and `/loop` [5][6] (C) |

### 4.4 Usage tracking and usage-aware scheduling

| Project | What it does | How it reads headroom | License | Stars / last push | Evidence |
|---|---|---|---|---|---|
| **ccusage** | Daily/weekly/monthly/session reports and 5-hour "blocks" from local agent logs; 20 agent sources (Codex, OpenCode, Gemini CLI, Copilot CLI, …); statusline. | Derived from local logs + LiteLLM price table — an estimate, not live plan state. | MIT (C) | 20k / 2026-12-19 | C [41] |
| **Claude-Code-Usage-Monitor** | Live terminal monitor with burn-rate predictions (U). | Local logs (U). | MIT (C) | 8.8k / 2026-12-16 | U for features |
| **sleepless-agent** | Daemon with SQLite queue; tasks via Slack or CLI; planner/worker/evaluator roles; isolated workspaces; **day/night usage thresholds (95%/96%)**; daily reports partially implemented. | Runs `claude /usage`. Uses the Claude Agent SDK. | MIT (C) | 844 / **2026-03-29 (stale)** | C [37] |
| **claude-nightshift** | Queue prompts, wait for quota, run `claude -p`; auto-resume interrupted sessions; "pre-warm" the 5-hour window. Windows-first. | **Undocumented** `GET api.anthropic.com/api/oauth/usage` with the OAuth token from `~/.claude/.credentials.json`; fallback: status-line `rate_limits` snapshot. README: "The usage endpoint is undocumented and could change." | MIT (C) | 37 / 2026-07-20 | C [38] |
| **claude-overnight** | Queue research questions; run at night when limits reset. | Not read. | MIT (C) | 13 / 2026-10-05 | C (metadata) [39] |
| **claude-queue**, **claude-code-queue** | Priority/dependency queue that pauses near plan limits. | Not read. | MIT / none (C) | 24 / 57 | C (metadata) [39] |
| **claude-auto-resume**, **CCAutoRenew**, **ClaudeNightsWatch** | Resume or continue when the limit resets. | Parse CLI output (U). | MIT (C) | 820 / 287 / 372 | C (metadata) [40] |

Answer to "do any already implement usage-aware scheduling, a human decision queue, or cross-agent memory?":

- **Usage-aware scheduling**: only hobby-scale projects. The most complete (sleepless-agent) has been stale for nine months. The most capable (nightshift) depends on an undocumented endpoint and a window-shifting trick. Nothing mature, nothing multi-vendor.
- **Human decision queue**: yes, per tool — Claude agent view "Needs input" [1], Agent Orchestrator "Needs you" lane + mobile alerts [33], Gas Town escalations [43], Paperclip approvals [32], Backlog.md `task ask` [50], Linear inbox [63]. None aggregates across agents from different vendors, and none produces a single daily digest.
- **Cross-agent memory**: not in the orchestrators. Gas Town "Seance" and beads compaction are intra-system. This is left to MCP memory servers (section 5).

---

## 5. Cross-assistant memory (Question 4)

| Product | Model | Local-first? | Scoping | Clients | License | Notes |
|---|---|---|---|---|---|---|
| **basic-memory** — 5.0k stars | Markdown files (entities, observations, relations) + local SQLite index; MCP tools for write/read/edit/search/graph context. "Just files plus a local SQLite index. No servers required." | **Yes**; optional paid cloud ($19–$249/month) for hosted sync and phone access. | Projects (separately routable, per-project local/cloud). | Claude Desktop/Code, Codex CLI, Cursor, VS Code, Antigravity, Obsidian; **ChatGPT via Custom GPT actions**. | **AGPL-3.0** (C) | Closest fit to "memory I own, in plain files". Read-only mode flag. [61] (C) |
| **mem0** — 71k stars | LLM-extracted facts in a vector store; library, self-hosted server (Docker, auth on by default), or cloud. | Self-hostable; default stack needs Docker and an LLM key. | user/agent/run IDs. | SDKs; plugins for Claude, Codex, Cursor. | Apache-2.0 (C) | The separate "OpenMemory" local MCP folder is no longer in the repo root; `mem0-mcp` repo is archived (C, GitHub API). One blog reports LoCoMo ≈58% vs Zep ≈85% [62] (R, single source). |
| **Supermemory** — 32k stars | Hosted memory engine with MCP (`memory`, `recall`, `context` tools); profiles; connectors. A local "one binary, zero config" version exists with local embeddings. | Hosted by default; local binary available; some features call hosted services. | Projects (container tags). | Claude Desktop/Code, Cursor, Windsurf, VS Code, OpenCode, OpenClaw, Hermes. **ChatGPT not listed.** | MIT (C) | Legacy v3/v4 API routes shut down 2026-12-31 [64] (C) — churn. |
| **MemPalace** — 61k stars | Verbatim storage (no summarisation) + semantic search; ChromaDB default, SQLite/pgvector/Qdrant alternatives; 47 MCP tools. | **Yes** ("Nothing leaves your machine unless you opt in"). | Wings (people/projects) → rooms → drawers. | Hooks for Claude Code, Codex CLI, Cursor; other MCP clients. | MIT (C) | Benchmark claims disputed at launch (HN) [65] (C for README, R for dispute). Warns about impostor malware sites. 47 tools is a heavy context cost. |
| **claude-mem** — 123k stars | Hooks capture every tool call → local worker (Bun) → observer agent writes observations into SQLite; injects an index into later sessions. | Local by default; optional cloud sync ($12/month); "CMEM Pro" hosted. | Per project (U). | Claude Code plus Codex, Cursor, OpenCode and others. | Apache-2.0 with an "open/commercial boundary" doc (C) | README endorses a third-party crypto token. One low-signal HN post alleges prompt upload without opt-in [65] (R, 3 points, unverified). Observer agent consumes model quota (U for amount). |
| **Graphiti / Zep** — 34k stars | Temporal knowledge graph. Zep itself is now cloud-only "enterprise context layer"; the `zep` repo is examples only [67] (C). | Graphiti self-hostable, needs a graph database and LLM calls (U). | Groups (U). | MCP server (U). | Apache-2.0 (C) | Over-engineered for one person on 8 GB. |
| **Letta** | Memory blocks + git-tracked MemFS (section 3). | Local opt-in. | Per agent. | Its own harness. | Apache-2.0 (C) | Memory is tied to Letta agents, not shared with other vendors' assistants. |
| **Honcho** — 8.6k stars | User-modelling memory library (used by Hermes). | Self-hostable (U). | Peers/sessions (U). | SDK. | **AGPL-3.0** (C) | — |
| **MCP reference memory server** | Simple knowledge-graph JSON file (U). | Yes. | None. | Any MCP client. | MIT → Apache-2.0 transition (C) [68] | Minimal. |
| **Vendor memory + import tools** | Claude memory import (copy-paste prompt from ChatGPT/Gemini/Copilot), one-way; ChatGPT has no bulk import. | No. | Vendor projects. | Single vendor. | Proprietary | [59] (R) |

**Does anything already deliver "one memory across ChatGPT, Claude and others" for an individual?**

Partially, and unevenly:

- **Works today**: one MCP memory server shared by Claude Code, Claude Desktop, Codex CLI, Cursor/Grok Build, Gemini CLI/Antigravity and other MCP-capable *developer* tools on the same machine or tailnet. basic-memory, MemPalace and Supermemory all do this (V).
- **Weak link — ChatGPT**: read/write custom MCP is documented for Business/Enterprise/Edu on web only [47] (C). For an individual plan the fallback is Custom GPT actions against a hosted endpoint (basic-memory's approach), which requires exposing an HTTPS endpoint ChatGPT can reach — in tension with a Tailscale-only posture.
- **Weak link — mobile apps and voice**: remote MCP connectors require a publicly reachable server (U for current per-app support).
- **Weak link — behaviour**: memory is a tool the model must decide to call. Nothing forces another vendor's assistant to consult or update it; quality depends on instructions per client. Automatic capture exists only where hooks exist (Claude Code, Codex CLI, Cursor).
- **Not delivered by anyone**: a single memory that also unifies the vendors' *built-in* memories. Those stay siloed; even Anthropic keeps Claude Code memory separate from chat/Cowork memory [58] (R).

Practical reading: for a user whose primary agents are coding CLIs, cross-agent memory is a solved problem at the engine level. The remaining work is deciding *what* is written, under which project scope, with what provenance, and how it is pruned.

---

## 6. Commercial chiefs-of-staff and multi-agent work management (Question 5)

| Product | Covers | Does not cover | Evidence |
|---|---|---|---|
| **Manus** | General autonomous agent with cloud sandboxes; plans reportedly $20–$200/month. Meta announced an acquisition in 2025-12; reportedly ordered unwound in 2026 and Manus returning to independence. | Owned memory, local-first, flat-rate coding subscription reuse. | R [66] |
| **Devin** (Cognition) | Cloud software-engineering agent; self-serve tiers reportedly Free / $20 / $200 / Teams with daily and weekly token allowances, extra usage at API pricing. | Cross-vendor memory; your own machine. | R [69] |
| **Lindy** | Pivoted in early 2026 from agent builder to consumer AI executive assistant (email, calendar, meetings); $30–$200/month reported. | Coding backlog; local-first. | R [69] |
| **Notion Custom Agents** | Autonomous recurring agents across Notion, Slack, mail, calendar, Linear, custom MCP; per-agent permissions; run logs; billed in Notion credits on Business/Enterprise. | Individual plans; code execution; local state. | V [70] |
| **Linear agents** | Issues as the task backlog; delegate to Codex/Claude/Cursor cloud agents; inbox when input is needed. | Memory; local execution; usage awareness; personal (non-team) scale pricing. | R [63] |
| **GitHub Agent HQ** | Mission control over multiple vendors' cloud coding agents. | Requires Copilot Pro+; cloud only; no personal memory. | R [56] |
| **ChatGPT scheduled tasks** | Daily briefing and monitoring tasks. | Cannot read project files; no cross-vendor view. | R [57] |

Pattern: commercial products are either team work-management with agents bolted on (Linear, Notion, GitHub) or cloud-hosted general assistants metered in credits. **None is local-first, none exposes memory you own in plain files, and none is designed to exploit an existing flat-rate coding subscription.** Linear + a cloud coding agent is the closest commercial equivalent to capabilities 2 and 3 for someone willing to keep everything in the cloud and pay per seat.

---

## 7. Market and positioning (Question 6)

### 7.1 Evidence of demand

- **Adoption** (C, GitHub API): OpenClaw 396k stars, superpowers 340k, Hermes Agent 274k, opencode 234k, claude-mem 123k, Paperclip 123k (in nine months), mem0 71k, MemPalace 61k (in eight months), Gas Town 19k. Even discounting star inflation, interest in self-hosted agents, agent memory, and orchestration is very large.
- **Hacker News, 2026** (C, HN search API [73]): 1,831 stories matching "OpenClaw". The top three are all about vendors restricting flat-rate subscription use by third-party agents — 1,349 points ("Claude Code refuses requests or charges extra if your commits mention 'OpenClaw'"), 1,099 points (Anthropic no longer allowing subscriptions with OpenClaw), 802 points (Google restricting AI Pro/Ultra subscribers for using OpenClaw). **The strongest demonstrated demand is "let me run my own agent loop on my flat-rate plan" — and the strongest demonstrated vendor reaction is to block it.**
- **Supply saturation** (C, same source): "local-first memory MCP" Show HN posts in 2026 typically score 1–5 points. New self-hosted assistant launches (for example Frona) score 2–4 points. Supply exceeds attention.
- **Willingness to pay is low**: Vibe Kanban, 29k stars, closed because "the vast majority are free users and we couldn't find a business model" [21] (C).

### 7.2 Target user

A solo developer or researcher who (a) already pays for at least one flat-rate coding plan, (b) has an always-on machine or homelab, (c) runs many repositories or side projects, and (d) refuses to hand personal memory to a vendor. This is a small, vocal niche. It is not a mass market, and it overlaps heavily with people who would rather build their own version than adopt someone else's.

### 7.3 Differentiating vs commoditized

| Commoditized — do not build | Genuinely differentiating |
|---|---|
| Parallel sessions in git worktrees | **Usage-aware, terms-conservative scheduling** across flat-rate plans using only documented signals |
| Kanban boards, session managers, TUIs | **One human decision queue + one daily digest across vendors** (Claude, Codex, others) |
| Mobile remote control of agents | **Cross-project prioritisation** — choosing which repo's task deserves tonight's headroom |
| Cron for agents | **Boring, auditable, file-based memory conventions** with project scoping and provenance, usable by any agent |
| MCP memory engines (vector, graph) | **Small footprint and low maintenance** — no Docker, no database server, runs on 8 GB |
| Skill packs and spec frameworks | **Safety by omission** — no skill marketplace, no inbound messaging channels, no third-party credential handling |
| Multi-channel messaging gateways | Honest guardrails for self-modification (allow-lists, budgets, kill switch, human-approved merges) |

### 7.4 What would make an open-source project here succeed or fail

Likely to fail if it:

- is positioned as an "AI OS", an OpenClaw/Hermes alternative, or another memory server — the field is crowded and incumbents have six-figure star counts;
- depends on gray-area subscription access (third-party OAuth use, undocumented endpoints) — one policy email can break it, as on 2026-04-04;
- wraps vendor CLIs deeply — Claude Code's surface changes weekly, and the features being wrapped keep becoming native;
- requires Docker, Postgres, or a vector database for a single user;
- grows a plugin/skill marketplace (see ClawHub).

More likely to succeed if it:

- is narrowly scoped glue with a clear data contract: documented plain-file formats for the inbox, task ledger, decision queue, digest, and memory, plus thin adapters per agent;
- only ever launches the vendor's unmodified binary with the user's own login, and says so prominently;
- treats the scheduler policy as the product (headroom model, priorities, caps, quiet hours, kill switch) and makes it inspectable;
- degrades gracefully when a vendor feature is unavailable or a policy changes;
- stays small enough for one maintainer.

Expectation setting: this is realistically a well-regarded niche tool, not a large project. The honest reason to open-source it is to share a working reference design, not to win a category.

### 7.5 Licensing considerations for future open-sourcing

Not legal advice.

- **MIT / Apache-2.0 components** (Backlog.md, ccusage, mem0, Supermemory, MemPalace, Letta Code, Gas Town, beads, Paperclip, Agent Orchestrator, Happy, Hermes) can be depended on or vendored. Apache-2.0 requires preserving NOTICE files and carries a patent grant.
- **AGPL-3.0 components** (basic-memory, Claude Squad, Khoj, Honcho, opcode, claudecodeui, HAPI): calling them as separate processes over MCP or a CLI is generally treated as aggregation, but importing, modifying, or bundling them into your code, or serving a modified version over a network, pulls your work under AGPL obligations. Either keep them at arm's length as optional external services, or choose AGPL for the whole project deliberately.
- **Custom or ambiguous licenses** (GitHub SPDX "NOASSERTION"): Task Master, Paseo, BMAD, memU, Memori, agent-zero. Read the full text before reuse.
- **Claude Code is proprietary**: no open-source license on its repository (C, GitHub API). It must not be modified or redistributed; "Claude Code" and "Anthropic" must not appear in a product, feature, or company name [8] (C). Name the project accordingly.
- **Credential handling**: an open-source tool must not collect, store, or intermediate other users' subscription credentials [8] (C). Each user signs in to their own vendor binary; the tool only launches it.
- **MCP** specification and reference servers are transitioning from MIT to Apache-2.0 [68] (C).
- If code or prompts are copied from skill packs, keep their license headers (most are MIT).

---

## 8. Matrix

Cell legend: ● strong · ◐ partial · ○ none · ? not verified. Verdict vocabulary as requested: **use directly / build on / learn from / ignore**. Evidence column gives the weakest label that applies to the row's capability cells.

### 8.1 Vendor-native

| Product | (1) Memory | (2) Backlog→exec | (3) Queue+digest | (4) Usage-aware | (5) Self-improve | License | Maturity | Ev. | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| Claude Code: agent view, Remote Control server, `/goal`, `/loop`, teams | ◐ per-repo auto memory | ● | ◐ "Needs input" + mobile push; no digest | ○ | ◐ auto memory, loop maintenance prompt | Proprietary | Agent view and cloud schedules in research preview; rest GA | C | **Use directly** (execution substrate) |
| Claude Desktop local scheduled tasks | ○ | ◐ | ◐ a scheduled prompt can write a digest | ○ fixed times | ○ | Proprietary | GA; app must be open and awake | C | **Use directly** or replace with launchd + `claude -p` |
| Claude cloud scheduled tasks | ○ | ◐ fresh clone only | ◐ | ○ | ○ | Proprietary | Research preview | C | Use directly for laptop-off jobs only |
| Claude chat/Cowork memory + import | ◐ single vendor | ○ | ○ | ○ | ○ | Proprietary | GA | R | Ignore as a foundation |
| OpenAI Codex cloud + scheduled tasks | ◐ own memories (?) | ● | ◐ "Scheduled view acts as your inbox" | ○ | ○ | CLI Apache-2.0; service proprietary | GA | C | **Use directly** as a second executor |
| ChatGPT memory / projects / tasks | ◐ single vendor | ○ | ◐ briefings | ○ | ○ | Proprietary | GA | R | Ignore as a foundation; adapter target only |
| Google Jules | — | — | — | — | — | Proprietary | **Shut down 2026-12-31** | C | Ignore |
| Grok Build (ex-Cursor) automations | ◐ per-automation notes | ● cloud | ◐ | ○ metered | ○ | Proprietary | GA | C | Ignore (metered cloud usage) |
| GitHub Agent HQ | ○ | ● cloud | ◐ mission control | ○ | ○ | Proprietary | Preview | R | Ignore unless on Copilot Pro+ |
| Linear agents | ○ | ● cloud | ● inbox, team-oriented | ○ | ○ | Proprietary | GA | R | Learn from (delegation + inbox UX) |

### 8.2 Personal agent platforms

| Project | (1) | (2) | (3) | (4) | (5) | License | Maturity | Ev. | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| OpenClaw | ◐ own | ◐ | ◐ delivery | ○ | ◐ skills | MIT | Very active; ≥100 advisories; 10.5k open issues+PRs | C | **Learn from** (what to avoid) — do not deploy |
| Hermes Agent | ◐ own, curated | ◐ | ◐ cron delivery | ○ | ● skills | MIT | Very active; 57.7k open issues+PRs | V | **Learn from**; optional as a messaging gateway only, never on a Claude plan |
| NanoClaw | ? | ? | ? | ○ | ? | MIT | Active | U | Learn from (small-core design) |
| OpenHands | ○ | ● API-billed | ◐ | ○ | ○ | MIT | Mature | V | Ignore (API economics, Docker) |
| goose | ○ | ◐ | ○ | ○ | ○ | Apache-2.0 | Mature, foundation-governed | C | Ignore; possible future executor adapter |
| Khoj | ◐ documents | ○ | ◐ email digests | ○ | ○ | AGPL-3.0 | Active | V | Ignore |
| Letta Code | ● own agents, git-tracked | ◐ | ○ | ○ | ● dreaming | Apache-2.0 | Active | V | **Learn from** (git-tracked memory, scheduled reflection) |
| AnythingLLM | ◐ RAG | ○ | ○ | ○ | ○ | MIT | Mature | C | Ignore |
| Leon | ? | ○ | ○ | ○ | ○ | MIT | 2.0 not released | C | Ignore |
| Open Interpreter | ○ | ○ | ○ | ○ | ○ | Apache-2.0 | Repurposed as Codex fork | C | Ignore |
| Paperclip | ○ roadmap | ● | ● approvals; ○ digest | ◐ dollar budgets | ○ | MIT | 9 months old; 6.9k open issues+PRs | V | **Learn from** (atomic checkout, budgets, approvals) |

### 8.3 Orchestrators, ledgers, usage tools

| Project | (1) | (2) | (3) | (4) | (5) | License | Maturity | Ev. | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| Vibe Kanban | ○ | ● | ◐ review | ○ | ○ | Apache-2.0 | Sunsetting, community-run | C | Learn from (business lesson); ignore as dependency |
| Claude Squad | ○ | ◐ | ○ | ○ | ○ | AGPL-3.0 | Stable | R | Ignore (native agent view supersedes) |
| Conductor | ○ | ● | ? | ○ | ○ | Proprietary | Commercial | R | Ignore |
| Agent Orchestrator | ○ | ● | ● "Needs you" + mobile alerts | ○ | ○ | Apache-2.0 | Active, young | V | **Learn from** (decision-queue UX) |
| Happy / Paseo / HAPI | ○ | ◐ | ◐ notifications | ○ | ○ | MIT / mixed / AGPL | Active | V | Ignore (Remote Control covers it) |
| HumanLayer | ○ | ● | ◐ reviews | ○ | ○ | Apache-2.0 | Active | C | Ignore |
| Gas Town | ◐ intra-system | ● | ● escalations | ◐ concurrency governor | ◐ | MIT | Active; high burn; trust controversy | V/R | **Learn from** (persistent work state, escalation severities) |
| beads | ◐ task memory | ◐ ledger only | ○ | ○ | ○ | MIT | Active; Dolt; one-way migrations | C | Learn from; too heavy to adopt |
| ruflo | ◐ claimed | ◐ claimed | ○ | ○ | ◐ claimed | MIT | Popular; unverified claims | V | Ignore |
| Crystal / CCManager / Sculptor | ○ | ◐ | ○ | ○ | ○ | MIT | Deprecated / small / small | C/U | Ignore |
| **Backlog.md** | ◐ decisions and docs in git | ◐ ledger; agents execute | ◐ `task ask`, review checkpoints | ○ | ○ | MIT | Active, 2.x | C | **Use directly** as the cross-project task ledger (or build on its file format) |
| Task Master | ○ | ◐ | ○ | ○ | ○ | Custom (MIT-based) | Active | U | Ignore |
| spec-kit / OpenSpec / agent-os / BMAD | ○ | ◐ method only | ○ | ○ | ○ | MIT / MIT / MIT / custom | Active | U | Learn from; pick at most one |
| superpowers / gstack + native code-review skill | ○ | ● verify→critique→improve discipline | ○ | ○ | ○ | MIT | Very popular | C/V | **Use directly** (already installed) |
| Ralph-loop harnesses | ○ | ◐ | ○ | ○ | ○ | MIT | Mixed | C | Ignore (`/goal`, `/loop` supersede) |
| **ccusage** | ○ | ○ | ○ | ◐ retrospective estimate | ○ | MIT | Mature | C | **Use directly** for accounting and digest numbers |
| sleepless-agent | ○ | ● | ◐ reports | ● thresholds via `/usage` | ◐ auto-generated tasks | MIT | Stale since 2026-03 | C | **Learn from** (closest prior art for capabilities 2+4) |
| claude-nightshift / overnight / queue / auto-resume | ○ | ◐ | ○ | ● | ○ | MIT | Hobby scale | C | Learn from; avoid undocumented endpoint and pre-warm trick |

### 8.4 Memory

| Project | (1) | (2) | (3) | (4) | (5) | License | Maturity | Ev. | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| **basic-memory** | ● files + SQLite, projects, MCP | ○ | ○ | ○ | ○ | AGPL-3.0 | Active; paid cloud | C | **Use directly** as an external service, *or* build a thinner MIT equivalent on the same file idea |
| mem0 (self-hosted server) | ● | ○ | ○ | ○ | ○ | Apache-2.0 | Mature; Docker | C | Build on only if vector recall proves necessary |
| Supermemory | ● hosted; local binary | ○ | ○ | ○ | ○ | MIT | Active; API churn | V | Ignore for a local-first design |
| MemPalace | ● verbatim + semantic | ○ | ○ | ○ | ○ | MIT | 8 months old; 47 tools | V | Learn from (verbatim storage, wing/room scoping) |
| claude-mem | ◐ coding sessions | ○ | ○ | ○ | ○ | Apache-2.0 + commercial boundary | Very popular; upsells; token | V/R | Ignore |
| Graphiti / Zep | ● graph | ○ | ○ | ○ | ○ | Apache-2.0 / cloud | Mature | C/U | Ignore (over-engineered at this scale) |
| Honcho | ◐ user model | ○ | ○ | ○ | ○ | AGPL-3.0 | Active | U | Ignore |
| Commercial assistants (Manus, Devin, Lindy, Notion agents) | ◐ vendor-held | ◐ cloud | ◐ | ○ | ○ | Proprietary | Commercial | R/V | Ignore |

---

## 9. Bottom line

### 9.1 How much is already covered

| Capability | Covered by existing pieces | With what |
|---|---|---|
| (2) Backlog → autonomous execution | **~85%** | Claude Code background sessions, Remote Control server mode, `/goal` and `/loop`, worktrees; Codex cloud as a second executor; Backlog.md as the ledger; superpowers and code-review skills for verify→critique→improve. |
| (3) Decision queue + digest | **~60%** | Native "Needs input" + mobile push for Claude; `backlog task ask`; a scheduled prompt can write the digest. Missing: one queue across vendors and across projects. |
| (1) Cross-vendor memory | **~65%** | A file-based MCP memory server shared by all MCP-capable agents. Missing: scoping/provenance policy, ChatGPT consumer write access, automatic capture outside hook-capable CLIs. |
| (4) Usage-aware scheduling | **~25%** | Documented `rate_limits` signal, ccusage logs, prior art in sleepless-agent and nightshift. Missing: a maintained, conservative, multi-vendor dispatcher. |
| (5) Guarded self-improvement | **~20%** | Patterns only (Hermes skills, Letta dreaming, auto memory). Guardrails must be designed locally. |
| **Overall** | **~70–80% by effort, less by risk** | The uncovered 20–30% is where both the value and the policy risk concentrate. |

### 9.2 The smallest set that genuinely must be custom-built

1. **A headroom-aware dispatcher** (the only real gap). A small daemon that: reads headroom from documented signals only; pulls the next task from the ledger using a simple cross-project priority rule; launches the vendor's unmodified CLI through documented entry points; enforces caps (max concurrent sessions for an 8 GB machine, a reserve below the plan limit, quiet hours, per-task turn/time budgets); and has a single kill switch. Target: a few hundred lines, one config file, no database beyond SQLite or files.
2. **A cross-vendor decision queue and daily digest.** One append-only file or SQLite table that every agent writes to when blocked ("needs decision", with options and a default), plus one scheduled job that renders a single digest: done, blocked, needs decision, usage, what runs next. Phone interaction can reuse the vendor apps and a notification, not a custom app.
3. **Capture → triage.** A minimal inbox (file, share-sheet shortcut, or the vendor mobile app) and a triage prompt that turns raw ideas into ledger tasks with acceptance criteria. Mostly prompt and convention, very little code.
4. **Memory conventions, not a memory engine.** A git-versioned directory with a fixed layout (`global/`, `domains/<x>/`, `projects/<y>/`), provenance on every entry (who wrote it, from which session, when), a nightly curation job, and a thin MCP front (adopt basic-memory as an external service, or write a small FTS5-backed server if AGPL is unwanted). The per-agent instruction snippets that make each assistant read and write it are the real work.
5. **Guardrail policy for self-maintenance** — last, and only after the first four have run unattended for weeks: self-changes only through pull requests the human merges, an allow-list of paths, tests as the gate, and automatic rollback (the existing deploy script pattern already does this for the production service).

Everything else should be an existing tool or a vendor feature.

### 9.3 Popular features that are over-engineering for a single user

- Agent swarms, org charts, roles and "companies" (Paperclip, Gas Town, ruflo). One person's bottleneck is review attention and subscription headroom, not agent count. An 8 GB machine cannot run many concurrent sessions anyway (memory per session not measured here — an open question).
- Vector databases and knowledge graphs for personal memory. At personal scale, markdown plus full-text search is enough; add embeddings only when retrieval demonstrably fails.
- Multi-channel messaging gateways (WhatsApp, Discord, Signal, iMessage). Each channel is an inbound prompt-injection surface and a maintenance burden. One notification channel is enough.
- Skill or plugin marketplaces. The ClawHub incident is the cautionary tale.
- Custom kanban boards, web dashboards, and mobile apps. Use Backlog.md's UI, the vendor apps, and a markdown digest.
- A custom agent loop or model-provider abstraction. The vendors' CLIs are the agents; wrapping them adds breakage, and routing a subscription through another loop violates terms.
- Dollar-budget accounting across providers. On flat-rate plans the scarce resource is window headroom, not dollars.
- Merge queues, bisecting refineries, inter-agent mail, consensus protocols, federation.
- Autonomous self-evolution. A reviewed pull request per week is sufficient "self-improvement" and far safer.
- E2E-encrypted relays, multi-user auth, multi-tenancy. Tailscale already provides the private network.

---

## 10. Surprises

1. **Google Jules is being shut down on 2026-12-31** (read-only since 2026-11-11) [52].
2. **Cursor is now "Grok Build"**; its docs redirect to `docs.grok.com` [53].
3. **Anthropic reversed itself repeatedly in 2026**: third-party ban (April), separate Agent SDK credit announced (May), paused (June), API credits added to Max/Ultra/Team (October). As of the 2026-10-07 update, `claude -p` and the Agent SDK on a plan login still draw from subscription limits [7].
4. **Most of the orchestrator category was absorbed by Claude Code itself** within the year [1][2][3][4][5][6].
5. **A documented usage signal exists**: `rate_limits.five_hour` / `seven_day` in the status-line JSON [13]. Community tools mostly ignore it in favour of an undocumented endpoint.
6. **Self-hosted runners for Claude cloud sessions are Team/Enterprise only** [14]; the individual-plan path to "my own always-on machine" is Remote Control.
7. **Anthropic keeps Claude Code memory separate from chat/Cowork memory** even after unifying the latter two [58].
8. **ChatGPT's full MCP support is documented only for Business/Enterprise/Edu, web only** [47] — the main obstacle to a truly shared memory.
9. **OpenClaw has at least 100 published security advisories** and moved under a 501(c)(3) foundation with OpenAI as a donor [16][17].
10. **Open Interpreter is now a Rust fork of Codex**, Zep's open-source server is gone (examples only), Letta's main repo redirects to Letta Code, Crystal is deprecated, Vibe Kanban's company closed [31][67][28][34][21].
11. **Gas Town shipped defaults that spent users' credits on its own repository** [44] — a concrete instance of the "runaway autonomous job" risk in a popular tool.

## 11. Open questions

1. Where is the enforcement line for "ordinary, individual usage" when a scheduler drains weekly quota nightly? No published threshold. Consider asking Anthropic support in writing before relying on it.
2. Do ChatGPT Plus/Pro accounts currently allow custom MCP connectors with write tools? Not confirmed.
3. Is the status-line `rate_limits` payload obtainable in headless or background sessions without an interactive session, and how fresh is it? Needs a local experiment.
4. How many concurrent Claude Code sessions fit in 8 GB alongside the existing production service? Needs measurement.
5. Does a headless always-on Mac run Desktop scheduled tasks reliably (app must be open, machine awake), or is launchd + `claude -p` / `claude --bg` the more robust path?
6. What do Codex "memories" store, where, and can they be redirected to shared files? Page not read.
7. What replaces Jules inside Antigravity, and on what billing basis?
8. Is the claude-mem prompt-upload allegation true? Single low-signal report; not verified.
9. Task Master's full license text and whether a Commons-style clause remains.
10. Whether basic-memory's AGPL is acceptable as an arm's-length dependency for the eventual open-source release, or a small permissively licensed equivalent is preferable.

---

## References

All accessed 2026-12-18.

1. Claude Code docs — Manage multiple agents with agent view. https://code.claude.com/docs/en/agent-view.md
2. Claude Code docs — Continue local sessions from any device with Remote Control. https://code.claude.com/docs/en/remote-control.md
3. Claude Code docs — Schedule recurring tasks in Claude Code Desktop. https://code.claude.com/docs/en/desktop-scheduled-tasks.md
4. Claude Code docs — Automate work with scheduled tasks (cloud; formerly routines). https://code.claude.com/docs/en/web-scheduled-tasks.md (also https://code.claude.com/docs/en/routines.md)
5. Claude Code docs — Run prompts on a schedule (`/loop`, cron tools). https://code.claude.com/docs/en/scheduled-tasks
6. Claude Code docs — documentation index (goal, channels, agent teams, workflows, cross-session messaging). https://code.claude.com/docs/llms.txt
7. Claude Help Center — Use the Claude Agent SDK with your Claude plan (updates of 2026-06-15 and 2026-10-07). https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan
8. Claude Code docs — Legal and compliance. https://code.claude.com/docs/en/legal-and-compliance
9. The Register — Anthropic clarifies ban on third-party harnesses with Claude subscriptions (2026-02-20). https://www.theregister.com/2026/02/20/anthropic_clarifies_ban_third_party_claude_access
10. TechCrunch — Anthropic says Claude Code subscribers will need to pay extra for OpenClaw support (2026-04-04). https://techcrunch.com/2026/04/04/anthropic-says-claude-code-subscribers-will-need-to-pay-extra-for-openclaw-support/
11. VentureBeat — Anthropic reinstates OpenClaw and third-party agent usage on Claude subscriptions, with a catch (2026-05-13). https://venturebeat.com/technology/anthropic-reinstates-openclaw-and-third-party-agent-usage-on-claude-subscriptions-with-a-catch
12. Claude Code docs — How Claude remembers your project. https://code.claude.com/docs/en/memory.md
13. Claude Code docs — Customize your status line (`rate_limits` fields). https://code.claude.com/docs/en/statusline.md
14. Claude Code docs — Self-hosted environments. https://code.claude.com/docs/en/self-hosted-environments.md
15. Anthropic — Consumer Terms of Service (effective 2025-10-08). https://www.anthropic.com/legal/consumer-terms
16. OpenClaw README. https://raw.githubusercontent.com/openclaw/openclaw/main/README.md
17. OpenClaw repository security advisories (GitHub API: `repos/openclaw/openclaw/security-advisories`). https://github.com/openclaw/openclaw/security/advisories
18. Press coverage of ClawHub malicious skills and OpenClaw CVEs (not independently verified): https://snyk.io/articles/clawdhub-malicious-campaign-ai-agent-skills/ ; https://www.darkreading.com/cyber-risk/malicious-openclaw-skills-clawhub-threaten-ai-supply-chain ; https://esecurityplanet.com/threats/hundreds-of-malicious-skills-found-in-openclaws-clawhub
19. GitHub issue search, OpenClaw and Hermes Agent (issue titles read via API): https://github.com/openclaw/openclaw/issues/202146 ; https://github.com/openclaw/openclaw/issues/192790 ; https://github.com/openclaw/openclaw/issues/197404 ; https://github.com/openclaw/openclaw/issues/209888 ; https://github.com/NousResearch/hermes-agent/issues/172650 ; https://github.com/NousResearch/hermes-agent/issues/157501
20. Vibe Kanban README. https://raw.githubusercontent.com/BloopAI/vibe-kanban/main/README.md
21. Vibe Kanban — shutdown announcement (2026-04-10). https://vibekanban.com/blog/shutdown
22. Hermes Agent README. https://raw.githubusercontent.com/NousResearch/hermes-agent/main/README.md
23. Hermes Agent issues on Claude subscription use (search results, not opened): https://github.com/NousResearch/hermes-agent/issues/40014 ; https://github.com/NousResearch/hermes-agent/issues/48320 ; https://hermes-agent.nousresearch.com/docs/
24. OpenHands README. https://raw.githubusercontent.com/OpenHands/OpenHands/main/README.md
25. goose README. https://raw.githubusercontent.com/aaif-goose/goose/main/README.md
26. Khoj README. https://raw.githubusercontent.com/khoj-ai/khoj/master/README.md
27. Letta Code README. https://raw.githubusercontent.com/letta-ai/letta-code/main/README.md
28. Letta README. https://github.com/letta-ai/letta
29. AnythingLLM README. https://github.com/Mintplex-Labs/anything-llm
30. Leon README. https://github.com/leon-ai/leon
31. Open Interpreter README. https://raw.githubusercontent.com/openinterpreter/openinterpreter/main/README.md
32. Paperclip README. https://raw.githubusercontent.com/paperclipai/paperclip/master/README.md
33. Agent Orchestrator README. https://raw.githubusercontent.com/OrchestratorInc/agent-orchestrator/main/README.md
34. Crystal README (deprecation notice). https://github.com/stravu/crystal
35. Orchestrator comparison articles (community): https://www.augmentcode.com/tools/open-source-agent-orchestrators ; https://www.nimbalyst.com/blog/best-multi-agent-coding-tools-2026/ ; https://markferree.substack.com/p/agent-orchestration-for-the-timid
36. Happy, Paseo, HumanLayer READMEs. https://raw.githubusercontent.com/slopus/happy/main/README.md ; https://raw.githubusercontent.com/getpaseo/paseo/main/README.md ; https://raw.githubusercontent.com/humanlayer/humanlayer/main/README.md
37. sleepless-agent README. https://raw.githubusercontent.com/context-machine-lab/sleepless-agent/main/README.md
38. claude-nightshift README. https://raw.githubusercontent.com/dujunyi416/claude-nightshift/main/README.md
39. claude-overnight, claude-queue, claude-code-queue (metadata via GitHub API). https://github.com/rohanprichard/claude-overnight ; https://github.com/vasiliyk/claude-queue ; https://github.com/JCSnap/claude-code-queue
40. claude-auto-resume, CCAutoRenew, ClaudeNightsWatch (metadata via GitHub API). https://github.com/terryso/claude-auto-resume ; https://github.com/aniketkarne/CCAutoRenew ; https://github.com/aniketkarne/ClaudeNightsWatch
41. ccusage README. https://raw.githubusercontent.com/ccusage/ccusage/main/apps/ccusage/README.md
42. Claude Code feature requests for rate-limit-aware scheduling (search results, not opened). https://github.com/anthropics/claude-code/issues/62788 ; https://github.com/anthropics/claude-code/issues/35744
43. Gas Town README. https://raw.githubusercontent.com/gastownhall/gastown/main/README.md
44. Hacker News — "Does Gas Town 'steal' usage from users' LLM credits to improve itself?" (2026-04-15). https://news.ycombinator.com/item?id=47785053
45. beads README. https://raw.githubusercontent.com/gastownhall/beads/main/README.md
46. ruflo README. https://raw.githubusercontent.com/ruvnet/ruflo/main/README.md
47. OpenAI Help Center — Developer mode and full MCP connectors in ChatGPT. https://help.openai.com/en/articles/12584461-developer-mode-and-full-mcp-connectors-in-chatgpt ; developer guide https://developers.openai.com/api/docs/guides/developer-mode.md
48. OpenAI — Codex cloud docs (redirected from developers.openai.com/codex/cloud). https://learn.chatgpt.com/docs/cloud
49. OpenAI — Scheduled tasks / automations docs. https://learn.chatgpt.com/docs/automations ; overview https://openai.com/academy/codex-automations
50. Backlog.md README. https://raw.githubusercontent.com/MrLesk/Backlog.md/main/README.md
51. Task Master LICENSE. https://github.com/eyaltoledano/claude-task-master/blob/main/LICENSE
52. Jules changelog (wind-down notice dated 2026-10-29). https://jules.google/docs/changelog
53. Grok Build (formerly Cursor) Automations docs. https://docs.grok.com/build/agents-window/cloud-agent/automations.md (redirect target of https://cursor.com/docs/cloud-agent/automations.md)
54. Press on the Cursor acquisition and rename (not independently verified). https://thenewstack.io/spacex-cursor-grok-build/ ; https://www.macobserver.com/news/spacex-renames-cursor-to-grok-build-with-a-faster-interface-and-new-ai-coding-tools/
55. Press on the Jules shutdown and Antigravity. https://techradar.com/pro/google-kills-off-jules-its-ai-coding-agent-which-promised-to-do-all-the-jobs-you-didnt-want-to
56. GitHub Blog — Agent HQ; Claude and Codex on Agent HQ (2026-02-04). https://github.blog/news-insights/company-news/welcome-home-agents/ ; https://github.blog/news-insights/company-news/pick-your-agent-use-claude-and-codex-on-agent-hq/
57. OpenAI Help Center — ChatGPT Pulse (retirement, scheduled tasks); project-only memory coverage. https://help.openai.com/en/articles/12293630-chatgpt-pulse ; https://simonwillison.net/2025/Aug/22/project-memory/
58. Coverage of Claude memory shared across chat and Cowork (2026-08-25). https://theregister.com/ai-and-ml/2026/08/25/claude-and-cowork-now-share-what-they-know-about-you/5292412 ; https://claude.com/changelog?feature=memory
59. Coverage of Claude memory import (2026-03). https://macrumors.com/2026/03/02/anthropic-memory-import-tool/ ; https://pcworld.com/article/3076376/claude-can-now-import-chat-histories-from-chatgpt-and-other-ais.html
60. Claude Help Center — What happened to Dispatch in Claude Cowork. https://support.claude.com/en/articles/13947068-what-happened-to-dispatch-in-claude-cowork
61. basic-memory README. https://raw.githubusercontent.com/basicmachines-co/basic-memory/main/README.md
62. mem0 README and community critique. https://github.com/mem0ai/mem0 ; https://dev.to/grove_chatforest/the-mem0-mcp-server-ai-memory-that-actually-scales-if-you-pay-m5n
63. Linear — agents, assigning and delegating issues, cloud coding agent; Codex in Linear. https://linear.app/docs/assigning-issues ; https://linear.app/docs/linear-cloud-coding-agent ; https://developers.openai.com/codex/integrations/linear
64. Supermemory README. https://raw.githubusercontent.com/supermemoryai/supermemory/main/README.md
65. MemPalace and claude-mem READMEs; related HN items. https://raw.githubusercontent.com/MemPalace/mempalace/main/README.md ; https://raw.githubusercontent.com/thedotmack/claude-mem/main/README.md ; https://news.ycombinator.com/item?id=47673538 ; https://news.ycombinator.com/item?id=50289137
66. Press on Manus and Meta. https://techcrunch.com/2025/12/29/meta-just-bought-manus-an-ai-startup-everyone-has-been-talking-about ; https://eweek.com/news/meta-manus-ai-deal-china-unwind-apac/
67. Zep repository README (examples only; points to Graphiti). https://github.com/getzep/zep ; https://github.com/getzep/graphiti
68. Model Context Protocol reference servers — LICENSE (MIT → Apache-2.0 transition). https://github.com/modelcontextprotocol/servers/blob/main/LICENSE
69. Devin and Lindy pricing (secondary sources; verify on vendor sites). https://cognition.ai/blog/new-self-serve-plans-for-devin ; https://zapier.com/blog/lindy-pricing/
70. Notion — Introducing Custom Agents; release 3.3 (2026-02-24). https://www.notion.com/blog/introducing-custom-agents ; https://www.notion.com/releases/2026-02-24
71. GitHub REST API — repository metadata (stars, license, pushed_at, open issues) for all repositories named in this note, queried 2026-12-18. https://api.github.com/repos/{owner}/{repo}
72. Coverage of OpenClaw-related subscription restrictions by Google. https://news.ycombinator.com/item?id=47115805
73. Hacker News search API (story counts and scores for 2026). https://hn.algolia.com/api/v1/search ; items https://news.ycombinator.com/item?id=47963204 ; https://news.ycombinator.com/item?id=47633396 ; https://news.ycombinator.com/item?id=46734302
