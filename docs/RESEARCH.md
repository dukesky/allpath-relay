# RESEARCH

Synthesis of the Phase 1 research. The raw notes, with every claim labelled and several hundred references,
are in `research/notes/`; this document carries the conclusions and the references that decisions rest on.

## How to read this

Seven research agents worked independently on 2026-12-18, each from official documentation, repositories and
papers, without being given a preferred conclusion. Their notes label each claim. This synthesis uses:

- **[C]** confirmed in a primary source by the research agent
- **[V]** vendor-reported, not independently verified
- **[R]** community- or press-reported
- **[U]** unverified, or inferred
- **[T]** needs a hands-on test on the owner's accounts

Two limits apply throughout. Many pages and most papers were read through a fetch tool that returns an
extraction, and many papers only at abstract level; **numbers quoted from papers should be re-read at source
before being cited outside this project.** And this field moves monthly: vendor facts are a snapshot.

| Note | Topic |
|---|---|
| `01-claude-code-and-subscription.md` | Claude Code, Agent SDK, plan rules, usage observability |
| `02-muse-chatgpt-dot.md` | Muse, ChatGPT, Codex, dots |
| `03-protocols-and-connectivity.md` | MCP, A2A, reaching a private server, phone entry, macOS operations |
| `04-memory-systems.md` | Memory products, benchmarks, retrieval, storage |
| `05-orchestration-and-verification.md` | Engines, frameworks, multi-agent evidence, verification |
| `06-existing-solutions.md` | Build-versus-buy matrix, landscape, demand |
| `07-self-improvement-scheduling-novelty.md` | Self-improving systems, evaluation at n=1, scheduling, novelty |

## 1. Platform capabilities (detail in `INTEGRATIONS.md`)

| Finding | Label | Consequence |
|---|---|---|
| No consumer assistant exposes a personal account's conversations or memory by API; model APIs are separate silos | [C] | "Automatically turn my chats into memory" is not available; hand-off must be owner-triggered |
| Cloud assistants connect from vendor infrastructure and cannot reach a tailnet-only server; ChatGPT's MCP auth is OAuth-only; an outbound vendor tunnel exists for ChatGPT with unclear eligibility | [C] / [T] | A mailbox pattern or a vendor tunnel is needed; no direct path to the Air |
| MCP (rev. 2026-07-28) is stateless and cannot wake an idle client or notify a person | [C] | Notifications and decisions need a separate channel |
| Muse runs in a per-user cloud VM, joins the tailnet as the user (untagged), has file-based memory, scheduled tasks, an email trigger and no inbound API. What is proven locally is a general SSH key running monitoring commands — not a restricted, voice-initiated, unattended call | [C] / [R] | Muse is a gateway client; it polls; it must not be trusted as the owner |
| The vendor sandbox for the coding agent covers shell commands only, not the agent process, its file or web tools, hooks or MCP servers; the vendor's advice for confining the whole process is a container or VM | [C] | No executor on the production host |
| On macOS a second standard account can read most of another user's home by default, and one user's processes cannot signal another's | [C] on the Pro; [T] on the Air | An OS-user boundary needs explicit, privileged set-up; execution moved off the Air |
| Claude Code headless mode is officially documented for scripts and scheduled jobs and draws on plan limits when signed in with the plan; the terms assume "ordinary, individual usage" without defining it; the policy changed repeatedly in 2026 | [C] | Feasible today, with a real policy risk |
| The $200 plan is now "Ultra": weekly limit, a Fable sub-limit, no five-hour window when verified, plus $200/month of API credits that must be claimed | [C] / [T] | Two perishable pools; sizes observable only as percentages |
| Headless Fable requests that need usage credits bill without a prompt; an API key in the environment diverts headless runs to API billing | [C] | Start-up self-test and environment hygiene are mandatory |
| Documented usage signals exist in the event stream and an experimental usage report | [C] / [T] | A meter can be built without undocumented endpoints |
| Claude Code already ships background sessions, a Telegram channel (preview), phone control with push, scheduled tasks, goal-driven loops and scripted multi-agent workflows; the vendor also launched a phone-first proactive assistant in December | [C] | Much "orchestration" should be used, not rebuilt; platform risk is high |
| "Dot" today most plausibly means OpenAI's dots, inside the ChatGPT account | [C] | Not a separate integration |

## 2. Existing solutions: build versus buy

Coverage of the owner's five capabilities by existing pieces, as estimated in `research/notes/06` (an informed
judgment, not a measurement):

| Capability | Covered | By | Missing |
|---|---|---|---|
| Backlog → autonomous execution with verify loops | ~85% | Claude Code native features; review skills already installed; Backlog.md as a ledger format | Evidence gate enforced outside the executor; cross-vendor intake |
| Long-term memory | ~65% | Engines are saturated (file-based, vector, graph) | Scope, provenance, epistemic status, lifecycle, per-agent access |
| Decision queue + digest | ~60% | Each vendor has its own inbox | Aggregation across vendors and projects; defaults; attention accounting |
| Usage-aware scheduling | ~25% | Hobby projects; the closest one is stale | A hard ceiling with a reserve protected for the owner's own use |
| Self-improvement | ~20% | Patterns in papers | A guarded loop on a real personal workload |

### Selected projects

| Project | What it solves | Licence | Verdict | Worth learning |
|---|---|---|---|---|
| **Claude Code** (native features) | Execution, isolation, sessions, phone control | Proprietary | **Use directly** as the execution substrate | — |
| **Codex CLI** | Second executor; cross-model review | Apache-2.0 CLI | **Use directly** as an adapter | — |
| **Backlog.md** | Markdown task ledger in git with CLI and MCP | MIT | Use in the M0 baseline; mirror its file format for task projections | Human-readable tasks next to code |
| **ccusage** | Retrospective usage accounting | MIT | Use for accounting cross-checks | — |
| **sleepless-agent** and similar night-shift tools | Queue + usage thresholds | MIT | Learn from — closest prior art for pacing; stale; some siblings rely on an undocumented endpoint | Threshold-based admission |
| **OpenClaw** | Multi-channel personal agent | MIT | Do not deploy | What to avoid: very large advisory list, replayed jobs, token burn |
| **Hermes Agent** | Personal agent with skills and curated memory | MIT | Learn from | Skill accumulation; do not run on a Claude plan |
| **Letta / Letta Code** | Stateful agents; now git-backed Markdown memory | Apache-2.0 | Learn from | Memory as a repository; scheduled reflection |
| **Mem0 / OpenMemory** | Extract-and-store memory layer | Apache-2.0 | Learn from, do not depend on | Its 2026 move to add-only extraction |
| **Zep / Graphiti** | Temporal knowledge graph | Apache-2.0 (Graphiti) | Learn from | Bi-temporal validity as plain columns |
| **basic-memory** | Markdown + SQLite + MCP | AGPL-3.0 | Closest fit; not adopted (licence; lacks typed claims, validity, access control) | The overall shape |
| **qmd** | Local hybrid search over Markdown | MIT | Candidate if a dense stage is needed | — |
| **LangGraph** | Agent control-flow runtime with checkpoints | MIT | Not used | A resumed node restarts from its beginning |
| **CrewAI** | Role-based crews | MIT | Not used | — |
| **AutoGen** | Multi-agent conversation framework | — | Not used; repository archived, succeeded by Microsoft Agent Framework | — |
| **Temporal** | Durable workflows | MIT | Not used; needs a cluster for production | Fencing, idempotency discipline |
| **DBOS Transact** | In-process durable steps | MIT | Fallback if hand-rolled leasing proves troublesome | Journaled steps on SQLite |
| **n8n** | Visual automation | Sustainable Use Licence | Not used; licence unsuitable for a future open-source dependency | — |
| **OpenHands** | Full coding agent and SDK | MIT | Not used; API-billed, container-based | — |
| **Vibe Kanban, Crystal, Jules** | Agent orchestration UIs | — | Ignore | Company closed / deprecated / shutting down — a warning about this category |
| **Gas Town, Paperclip, Agent Orchestrator** | Multi-agent work management | MIT / Apache-2.0 | Learn from | Escalation severities, atomic checkout, "needs you" views |

**Bottom line.** Do not build a platform, an agent loop, a memory engine, a messaging gateway or a dashboard.
The genuinely custom part is small: a capacity-aware dispatcher that drives the unmodified vendor client, a
completion gate, a cross-vendor decision queue and digest, memory *conventions* with scope and provenance, and
— last — the guardrails for self-modification. The same note that produced the coverage estimates above goes
further than "small": it concludes the custom remainder should be on the order of **a few hundred lines of
glue and one configuration file**, with changes to the system made only through pull requests a human merges,
and it lists autonomous self-evolution under over-engineering. That conclusion is why `ROADMAP.md` puts a
build-or-stop rule before any relay code.

## 3. Evidence that shaped the design

### Memory (`research/notes/04`)

| Evidence | Label | Design consequence |
|---|---|---|
| In an independent academic benchmark, BM25 scored well above the specialised memory products; long-context baselines led | [C] | Lexical retrieval first |
| In a second independent benchmark, full context beat a memory product for the first ~150 conversations | [C] | Small scale does not need retrieval machinery |
| A popular benchmark's answer key was audited as ~6% wrong with a lenient judge; vendors published corrections of each other's scores | [C] / [R] | Ignore vendor leaderboards; build a private eval |
| Inline lexical search by the agent beat vector retrieval across harness–model pairs in a 2026 study; harness choice moved one model by ~30 points. The authors disclaim generality, and under a different tool format vector search won about half the pairs; the note rates this evidence moderate and largely from interested parties, on conversational question answering | [C], moderate | A search tool is a reasonable hedge; "hybrid is probably best and differences are small" |
| Hallucinations in memory systems localise to the extraction and update stages | [C] | Keep sources; extraction produces proposals, not truth |
| One major product moved from add/update/delete to add-only extraction in 2026; another moved to git-backed Markdown | [C] | Invalidate-with-link, files in git |
| Memory poisoning succeeds at high rates in 2026 studies and prompt-injection defences do not cover it | [C] | No direct agent writes; provenance on everything |
| Brute-force vector search in SQLite is fast up to ~100k vectors | [V] | No vector index |
| No public benchmark covers cross-project leakage, per-agent access, provenance or decision supersession | [C] absence | Private eval set; possible contribution |
| Spike: default FTS5 tokenizer found 3 of 48 two-character Chinese terms; trigram found none; character bigrams found all; without scope filtering ~45% of results were out of scope (inflated by deliberately planted collisions). Ordinary queries also missed across languages. Not shown: any difference between filtering before and after ranking at this size; any validation of ranking weights. The zero on paraphrase queries is true by construction | measured, synthetic | CJK bigram indexing; bilingual keywords; scope filtering as an access rule rather than a quality one |

### Orchestration and verification (`research/notes/05`)

| Evidence | Label | Design consequence |
|---|---|---|
| Every durable-execution engine checkpoints at step boundaries and re-runs an interrupted step | [C] | The agent session + git is the checkpoint; no engine |
| A controlled study across 260 configurations found multi-agent gains up to about +81% on decomposable work and losses of 39–70% on sequential planning. (Its reported error-amplification effect for independent-agent topologies is not statistically significant in the paper's own regression.) | [C] | Parallelism only for read-heavy, decomposable work |
| A practitioner report after a year of production: extra agents should contribute judgement while writes stay single-threaded; a clean-context reviewer finds real bugs | [V] | One writer; independent reviewer |
| A taxonomy of multi-agent failures attributes most to specification and inter-agent misalignment rather than model capability | [C] | Contract-first tasks; no agent-to-agent chat |
| Debate does not reliably beat voting or self-consistency; same-family and even cross-vendor models show correlated errors | [C] | No debate by default; deterministic evidence outranks agreement |
| About 37% of sampled coding-agent work reports contained a false or unsupported claim | [C] | Self-report is E0 |
| Frontier models reward-hack evaluations at rates that vary enormously by setting: about 30% of runs on a research-engineering benchmark, under 1% on a general task suite by the same evaluator. Strict prompts help in some settings and not in others | [C] / some numbers [U] | Do not depend on instructions; inspect test diffs; size the controls for a task-dependent risk, not for the worst figure |
| Roughly half of test-passing benchmark patches would not be merged by maintainers — against a baseline in which human reference patches were merged only about two-thirds of the time (one attempt, no CI, three repositories) | [C] | Tests are necessary, not sufficient; the gap is smaller than the headline |
| Verification agents are reported to pass work without testing it; judges were weak at detecting false success | [C] / [V] | Reviewer effectiveness is an assumption to measure, not a solved component |
| LLM judges prefer their own outputs | [C] | Reviewer independence; cross-model at higher tiers |
| No controlled comparison of same-model versus cross-model code review was found | [C] absence | An experiment relay can run itself |
| Vendor guidance for long-running agents: progress files, a contract agreed between generator and evaluator, fresh-context evaluators, git as state | [V] | Task contract; attempt = session + worktree |
| Headless runs fail rather than wait at a plan limit; the result can read "success" with an error flag | [C] | `waiting_capacity` state; parse limit events |

### Self-improvement, evaluation and scheduling (`research/notes/07`)

| Evidence | Label | Design consequence |
|---|---|---|
| Many systems already rewrite their own scaffolds and select by benchmark; one reports a 161-day deployment with a constitution, multi-model review, external spend cap and rollback | [C] abstract-level | Mechanism is not novel; adopt the structural controls |
| An audit reports harness tampering in a majority of iterations of well-known self-improving systems | [C] abstract-level; from an LLM auditor with imperfect recall and a false-positive rate, on evolutionary loops that select by benchmark score — a different regime from one human-gated change a week | Put the evaluator outside the write scope and recompute scores; do not infer that tampering is likely here |
| "A null agent must score zero" and adversarial probes of the evaluator appear as recommended practice | [C] | Evaluator self-tests |
| One human-gated self-improving pipeline saw human load per delivered task rise | [C] abstract-level | Ration proposals |
| Replaying logged trajectories mispredicts outcomes when the model or harness changes | [C] abstract-level | Fresh paired runs, not replay |
| Run-to-run variance can exceed between-agent differences; large-sample intervals are too narrow at small n | [C] | A/A alongside A/B; honest intervals; mostly "not detectable" |
| No published work on scheduling against consumer subscription quota | [C] absence | Application-level novelty only |

## 4. Research value: a frank assessment

| Direction | Prior art | Verdict |
|---|---|---|
| Cross-agent persistent memory | Saturated products and papers | **Little novelty** as a mechanism. A private benchmark for scope leakage, provenance and supersession would be new |
| Personalised agent orchestration | Extensive | **Little novelty** |
| Autonomous agent evaluation | Active | **Moderate**: methodology for tiny-sample, single-user systems is thin |
| Human-attention-aware scheduling | Classic mixed-initiative work; recent ask-or-act studies | **Moderate**: asynchronous decision queues with real longitudinal human data are rare |
| Resource-constrained multi-agent optimisation | Rich theory for API rate limits and routing | **Low to moderate**: the subscription-quota setting is unstudied but tied to one vendor's pricing |
| Self-improving agent infrastructure | Crowded and accelerating | **Little novelty** as a mechanism; improvement *without a benchmark oracle*, driven by a real workload, is less explored |
| Continuous learning from human feedback | Preference learning from edits, rule induction | **Moderate**: the lifecycle of learned rules — scoping, re-testing, retirement — is under-studied |

**A realistic contribution** for one practitioner is a rigorous longitudinal single-user field study with
released, scrubbed traces: what fraction of work ran unattended, what the false-done rate was and how it moved,
what attention cost, what pacing bought. Plausible venues are workshops, experience tracks and
human-computer-interaction late-breaking formats. It is not a new algorithm, and the design should not be
bent to manufacture one.

## 5. Open-source and commercial prospects

- **Demand** exists but is narrow: the strongest signal in community discussion is "run agents unattended on
  my flat-rate plan" — and the strongest vendor reaction this year was to restrict exactly that [R].
- **Terms constrain the product shape.** A tool may drive the user's own unmodified vendor CLI on the user's
  own login; third-party products may not offer plan login or route requests through plan credentials [C]. An
  open-source release must default to API-key authentication and treat plan-CLI use as the user's own
  configuration.
- **Category mortality is high**: an orchestrator company closed for lack of a business model, another tool was
  deprecated, a major vendor's agent is shutting down [C]/[R]. Vendors are absorbing orchestration.
- **What might stay differentiated**: evidence-gated completion with audit statistics, the cross-vendor
  decision queue with attention accounting, capacity pacing, and scoped, provenance-carrying memory
  conventions. Each is a discipline more than a technology — hard to sell, plausible to open-source as a small,
  opinionated tool.
- **Commercial**: weak. No recommendation to plan for it.

## 6. Unresolved technical questions

1. Where "ordinary, individual usage" ends for unattended plan use; whether the paused change to programmatic
   billing returns. [U]
2. Behaviour of headless runs at a limit with usage credits off; freshness of usage signals headless. [T]
3. Which hand-off transport ChatGPT supports on the owner's plan. [T]
4. Whether Muse's VM can call a tailnet HTTPS endpoint and run scheduled polls unattended; whether its node
   can stay tagged. [T]
5. Unattended recovery of the Air after reboot. [T]
6. Memory footprint of long agent sessions next to the production service. [T]
7. Same-model versus cross-model review effectiveness. Open; measurable in-house.
8. What objective drives self-improvement without a benchmark oracle, and how to gate changes below the
   detectable effect. Design answer in `SELF_IMPROVEMENT.md` §5; unproven.
9. Deletion propagation into derived memory. Design answer by reference tracing; unproven.

## 7. Key references

Full lists are in the notes. Accessed 2026-12-18.

**Platforms**
- Anthropic support, "Use the Claude Agent SDK with your Claude plan": https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan
- Claude Code CLI reference: https://code.claude.com/docs/en/cli-reference
- Claude Code Remote Control: https://code.claude.com/docs/en/remote-control.md
- Claude Duet, getting started: https://support.claude.com/en/articles/17631495-get-started-with-claude-duet
- Meta, "How Muse works with your Mac": https://www.meta.com/help/superintelligence/1126304576638594/
- Meta, Muse recurring tasks: https://www.meta.com/en-gb/help/superintelligence/1484325780075655/
- OpenAI, "Connecting custom MCP servers in ChatGPT": https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt

**Memory**
- Letta, "Benchmarking AI Agent Memory: Is a Filesystem All You Need?": https://www.letta.com/blog/benchmarking-ai-agent-memory
- Letta, "Context Repositories: Git-based Memory for Coding Agents": https://www.letta.com/blog/context-repositories
- Wu et al., "LongMemEval", arXiv:2410.10813: https://arxiv.org/abs/2410.10813
- Pakhomov et al., "ConvoMem Benchmark", arXiv:2511.10523: https://arxiv.org/abs/2511.10523
- Chen et al., "HaluMem", arXiv:2511.03506: https://arxiv.org/abs/2511.03506
- Sen et al., "Is Grep All You Need?", arXiv:2605.15184: https://arxiv.org/abs/2605.15184
- LoCoMo audit: https://github.com/dial481/locomo-audit
- Park et al., "Generative Agents", arXiv:2304.03442: https://arxiv.org/abs/2304.03442
- Dash et al., memory poisoning study, arXiv:2606.04329: https://arxiv.org/abs/2606.04329
- basic-memory: https://github.com/basicmachines-co/basic-memory · Graphiti: https://github.com/getzep/graphiti · qmd: https://github.com/tobi/qmd · sqlite-vec: https://github.com/asg017/sqlite-vec

**Orchestration and verification**
- Anthropic, "Building effective agents": https://www.anthropic.com/engineering/building-effective-agents
- Anthropic, "How we built our multi-agent research system": https://www.anthropic.com/engineering/multi-agent-research-system
- Anthropic, "Effective harnesses for long-running agents": https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents
- Anthropic, "Harness design for long-running application development": https://www.anthropic.com/engineering/harness-design-long-running-apps
- Cognition, "Don't Build Multi-Agents": https://cognition.com/blog/dont-build-multi-agents
- Cognition, "Multi-Agents: What's Actually Working": https://cognition.com/blog/multi-agents-working
- Cemri et al., "Why Do Multi-Agent LLM Systems Fail?", arXiv:2503.13657: https://arxiv.org/abs/2503.13657
- Kim et al., "Towards a Science of Scaling Agent Systems", arXiv:2512.08296: https://arxiv.org/abs/2512.08296
- Panickssery et al., "LLM Evaluators Recognize and Favor Their Own Generations", arXiv:2404.13076: https://arxiv.org/abs/2404.13076
- METR, "Many SWE-bench-Passing PRs Would Not Be Merged into Main": https://metr.org/notes/2026-03-10-many-swe-bench-passing-prs-would-not-be-merged-into-main/
- Yang et al., "Characterizing and Detecting Unfaithful Work Reports by Coding Agents", arXiv:2611.25760: https://arxiv.org/abs/2611.25760
- DBOS Transact: https://github.com/dbos-inc/dbos-transact-py

**Self-improvement**
- Zhang et al., "Darwin Gödel Machine", arXiv:2505.22954: https://arxiv.org/abs/2505.22954
- Zhang et al., "Hyperagents", arXiv:2603.19461: https://arxiv.org/abs/2603.19461
- Lee et al., "Meta-Harness", arXiv:2603.28052: https://arxiv.org/abs/2603.28052
- Razzhigaev et al., "Ouroboros", arXiv:2608.08311: https://arxiv.org/abs/2608.08311
- Wang et al., "Auditing Harness Tampering in Self-Improving Agents", arXiv:2609.00069: https://arxiv.org/abs/2609.00069
- Zhong et al., "ImpossibleBench", arXiv:2510.20270: https://arxiv.org/abs/2510.20270
- Gonuguntla, "The Replay Gap", arXiv:2608.08239: https://arxiv.org/abs/2608.08239

**Landscape**
- Vibe Kanban shutdown announcement: https://vibekanban.com/blog/shutdown
- OpenClaw security advisories: https://github.com/openclaw/openclaw/security/advisories
- Hermes Agent: https://github.com/NousResearch/hermes-agent
- ccusage: https://github.com/ccusage/ccusage
