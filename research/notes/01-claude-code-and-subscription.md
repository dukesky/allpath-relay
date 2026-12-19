# 01 — Claude Code, Claude Agent SDK, and Claude subscription: capability report

- **Research date:** 2026-12-18 (all URLs accessed this date)
- **Scope:** facts only, no system design. Primary sources: `code.claude.com/docs`, `platform.claude.com/docs`, `support.claude.com`, `anthropic.com/legal`, `claude.com/pricing`, plus read-only inspection of the locally installed CLI (`claude --version` → `2.1.319`, `claude --help`, subcommand `--help`, `claude auth status --json`). No prompt was sent to a model and no setting was changed.
- **Quoting note:** source text is paraphrased closely rather than quoted. Open the cited URL for exact wording before relying on any policy sentence.

## Claim labels

| Label | Meaning |
|---|---|
| **CONFIRMED** | Read in an official/primary source (or in the local CLI's own help output) during this session. Reference number given. |
| **PREVIEW** | Confirmed, and the source itself labels the feature experimental / beta / research preview / alpha. |
| **COMMUNITY** | Reported by third parties (press, open-source tools, GitHub issues); not in official docs. |
| **UNVERIFIED** | Could not be verified, or is my inference from confirmed facts. Stated plainly. |

---

## 0. Things that changed since older knowledge (read first)

| Fact | Label | Ref |
|---|---|---|
| The $200/month individual plan is now called **Ultra**. "Ultra is the new name for the Max 20x plan, and Max is the new name for Max 5x" (paraphrase); existing Max 20x subscribers were moved automatically with no price change. | CONFIRMED | [4][60] |
| Ultra is described as 10x Pro weekly usage with **no five-hour session limit for "verified" accounts**; a weekly all-model limit and a separate weekly Fable limit remain. Unverified Ultra accounts get a temporary five-hour limit. Verification is automatic (account/payment history); you can tell by the absence of a "Current session" bar in Settings > Usage. | CONFIRMED | [4][5][61] |
| Max ($100) and Ultra ($200) now include **monthly API credits** ($100 / $200) for the Claude Platform, separate from plan limits (since 2026-10-07). | CONFIRMED | [1][2][61] |
| A planned move of programmatic usage (Agent SDK, `claude -p`, third-party apps) to a separate credit pool was **paused on 2026-06-15** and is not in effect. | CONFIRMED | [1] |
| Current model line-up in Claude Code: Fable 5.2 / 5.1 / 5 (top tier, never the default), Opus 5.5, Sonnet 5.5, Haiku 5.5. | CONFIRMED | [21] |
| Auto mode (classifier-reviewed permissions) is now the built-in starting permission mode for interactive terminal/VS Code sessions (v2.1.283+), but `claude -p` and Agent SDK runs start in Manual (`default`) mode (v2.1.302+). | CONFIRMED | [49] |
| The usage-policy page is dated effective 2026-12-08; the Consumer Terms page still shows effective 2025-10-08. | CONFIRMED | [10][11] |
| The locally installed CLI is v2.1.319; current docs reference behaviour up to v2.1.349 (for example the `usage_limit` field on retry events needs v2.1.348). Some documented features therefore need `claude update` first. | CONFIRMED | [15][68] |

---

## 1. Headless / programmatic execution

### 1.1 `claude -p` (print / non-interactive mode)

All rows CONFIRMED from the local `claude --help` (v2.1.319) [68] and/or the headless and CLI reference pages [15][16], unless marked.

| Capability | Detail | Ref |
|---|---|---|
| Invocation | `claude -p "<prompt>"`; reads piped stdin (capped at 10 MB). Exit code 0 on success, non-zero on failure; some in-run failures (for example missing auth) are printed as the result on stdout. | [15] |
| Output formats | `--output-format text` (default), `json` (single result object), `stream-json` (NDJSON events). With `--verbose --include-partial-messages` you get token-level `stream_event`s. | [15][68] |
| JSON result fields | `result`, `session_id`, `is_error`, `subtype`, `total_cost_usd`, per-model usage, `permission_denials`, `structured_output` (when a schema is given), `terminal_reason`, `credential_expires_at` (SDK ≥ 0.3.318). `is_error` can be `true` while `subtype` is still `success` when an API error such as a rate limit ends the run. | [15][22] |
| Structured output | `--json-schema '<JSON Schema>'` with `--output-format json`; result appears in `structured_output`. The field is absent if the run ended without valid structured output. `format` keywords are accepted but not enforced. | [15] |
| Input formats | `--input-format text` or `stream-json` (realtime streaming input; multiple user messages into one long-lived process). `--replay-user-messages` echoes them back for acknowledgement. | [68] |
| Session control | `-c/--continue` (most recent in cwd), `-r/--resume <id or name>` (also accepts an absolute path to a `.jsonl` transcript), `--fork-session`, `--session-id <uuid>` (choose the ID up front), `-n/--name`, `--no-session-persistence`. Resume by ID works from a different directory on the same machine. | [15][68] |
| Turn / budget caps | `--max-turns N` (documented as print-mode only, no limit by default; **not listed in the local `--help` output** but present in the CLI reference). `--max-budget-usd <amount>` (print mode only). The budget is checked against a **client-side cost estimate at list prices**, can be overshot by one response plus running subagents, and counts only the current call (not totals restored from a resumed session). | [16][24][68] |
| Tool control | `--allowedTools`, `--disallowedTools` (permission-rule syntax, e.g. `Bash(git commit *)`), `--tools` (restrict the built-in tool set, `""` disables all), `--add-dir`. | [15][68] |
| Permission modes | `--permission-mode` with choices `acceptEdits`, `auto`, `bypassPermissions`, `manual` (alias of `default`), `dontAsk`, `plan`. `--dangerously-skip-permissions`, `--allow-dangerously-skip-permissions`. | [49][68] |
| Unattended prompts | `--permission-prompts none` (v2.1.259+): anything that would prompt is denied, Claude is told not to retry, tools that need a human answer (`AskUserQuestion`) are removed, unanswered MCP elicitations are cancelled. Persistent equivalent: `permissions.denyInsteadOfPrompting: true`. `--permission-prompt-tool` delegates prompts to an MCP tool. | [15] |
| Restricted mode | `--restricted`: removes command-running tools and WebFetch unless named in `--tools`, ignores user/project/local settings, confines file tools to working dirs, refuses `bypassPermissions`. | [68] |
| Bare mode | `--bare`: skips hooks, skills, plugins, MCP auto-discovery, auto memory, CLAUDE.md; **never reads OAuth/keychain or `CLAUDE_CODE_OAUTH_TOKEN`** — auth is strictly `ANTHROPIC_API_KEY` or `apiKeyHelper`. Docs say bare is recommended for scripted calls and will become the default for `-p` in a future release. Background tasks are unavailable in bare mode. | [15][68] |
| System prompt | `--system-prompt`, `--append-system-prompt` (+ `-file` forms per docs), `--system-prompt-snapshot on|off`, `--exclude-dynamic-system-prompt-sections`. | [15][68] |
| Model / effort | `--model <alias or id>`, `--fallback-model <list>`, `--effort low|medium|high|xhigh|max`. | [68] |
| MCP | `--mcp-config <files or JSON>`, `--strict-mcp-config`. With `-p`, pending servers are awaited up to `MCP_TIMEOUT` (30 s default). `system/init` lists `mcp_servers` and `mcp_server_errors`. | [15][68] |
| Subagents | `--agents <json-or-file>`, `--agent <name>`, `--forward-subagent-text` (stream subagent text/thinking with `parent_tool_use_id`). | [15][68] |
| Worktrees | `-w/--worktree [name]` creates a git worktree for the session; `--tmux` with it. Subagents can declare `isolation: worktree`. | [67][68] |
| Hooks in stream | `--include-hook-events` (stream-json only). | [68] |
| Background at exit | After the turn ends a `-p` run waits for background commands, subagents, workflows, Monitor watches and pending `/loop` wakeups; default 10-minute idle ceiling (`CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS`, `0` = no ceiling). Reaching `--max-budget-usd` stops remaining background work. | [15] |
| Signals | SIGTERM → exit code 143, in-progress turn left unfinished, `SessionEnd` hooks run. SIGINT (or SDK `interrupt()`) ends the turn cleanly. `CLAUDE_CODE_RESUME_INTERRUPTED_TURN=1` continues an interrupted turn on resume. | [15] |
| Slash commands in `-p` | User skills/custom commands work (`/skill-name` as the prompt). `/model`, `/effort`, `/config key=value`, `/mcp`, `/rename`, `/output-style` have argument forms. Terminal-only commands such as `/login` are unavailable. | [15] |
| Retry events | `system/api_retry` events carry `attempt`, `max_retries`, `retry_delay_ms`, `error_status`, `error` category (`rate_limit`, `overloaded`, `authentication_failed`, `billing_error`, …) and, with the retry watchdog on, a `usage_limit` object (`resets_at`, `rate_limit_type`). | [15] |
| Trust behaviour | A `-p` run shows **no workspace-trust dialog** and, unless `--bare`, runs hooks from the project's `.claude/settings.json` and connects servers from its `.mcp.json` even in a never-trusted folder. | [15][58] |

### 1.2 Background sessions from the shell (agent view) — PREVIEW

| Capability | Detail | Label | Ref |
|---|---|---|---|
| `claude --bg "<prompt>"` | Starts a detached session and prints a short ID. Cannot be combined with `-p`. With `--resume <session-id>` it continues that session in the background. | PREVIEW (agent view is a research preview) | [38][68] |
| Management commands | `claude agents` (TUI), `claude agents --json [--all] [--cwd]`, `claude attach <id>`, `claude logs <id>`, `claude stop <id>`, `claude respawn <id>|--all`, `claude rm <id>`, `claude daemon status|logs`. | PREVIEW | [38][68] |
| Script-readable state | `claude agents --json` is documented as the supported way to read session state from outside: `state` ∈ `working|blocked|done|failed|stopped`, `status` ∈ `busy|waiting|idle`, `waitingFor`, `sessionId`, `pid`. Files under `~/.claude/jobs/<id>/` are explicitly not a stable interface. | PREVIEW | [38] |
| Supervisor | A background service hosts sessions; survives terminal close and machine sleep; **sessions stop on shutdown/reboot**. Idle unattached sessions may have their process stopped after about an hour (conversation kept on disk). If the supervisor dies, sessions stop unless a new one connects within roughly a minute. | PREVIEW | [38] |
| Isolation | A dispatched background session moves into its own git worktree under `.claude/worktrees/` before editing files. | PREVIEW | [38] |
| Quota | Each background session draws subscription usage independently. | CONFIRMED | [38] |

### 1.3 Claude Agent SDK (Python `claude-agent-sdk`, TypeScript `@anthropic-ai/claude-agent-sdk`)

| Capability | Detail | Label | Ref |
|---|---|---|---|
| Architecture | The SDK is a library that **spawns the `claude` CLI as a subprocess** and talks to it over stdio; one session = one subprocess. Sizing guidance: about 1 GiB RAM, 5 GiB disk, 1 CPU per agent as a starting floor; memory grows with session length. | CONFIRMED | [13][26] |
| Entry points | `query()` (both languages); Python `ClaudeSDKClient` for multi-turn; TypeScript `continue: true`; `startup()` / `prewarm()` helpers appear in the TS reference. The page for the "TypeScript V2 session API" is titled as removed. | CONFIRMED | [22][25][71] |
| Sessions | Capture `session_id`; `resume` by ID; `continue` most recent in cwd; **fork** (new session with a copy of history); `persistSession: false` (TS) for in-memory only. Helpers: `listSessions`/`list_sessions`, `getSessionMessages`, `getSessionInfo`, `renameSession`, `tagSession`, `fork_session`. Transcripts are JSONL under `~/.claude/projects/<encoded-cwd>/<session-id>.jsonl`. | CONFIRMED | [25][23] |
| External session storage | `sessionStore` / `session_store` adapter mirrors transcripts to your own backend so another host can resume. | CONFIRMED | [25] |
| Streaming input | Send multiple messages (and images) into a running agent; interrupt support. A message queued when `maxTurns` ends a turn starts a new turn. | CONFIRMED | [24] |
| Subagents | Programmatic `agents` option (`AgentDefinition` with `tools`, `model`, `maxTurns`, `permissionMode`) or filesystem `.claude/agents/`. Defaults: nesting depth 3 (`CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH`), at least 20 concurrent (`CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS`). Subagents can be resumed. | CONFIRMED | [28] |
| Hooks | In-process callbacks for lifecycle events (PreToolUse, PostToolUse, Stop, SubagentStart/Stop, Notification, etc.); can modify tool input, block, auto-approve, make HTTP calls. CLI hook events documented include SessionStart, UserPromptSubmit, PreToolUse, PermissionRequest, PostToolUse, PermissionDenied, Notification, SubagentStart/Stop, TaskCreated/Completed, Stop, StopFailure, PreCompact/PostCompact, WorktreeCreate/Remove, SessionEnd, Elicitation, FileChanged, ConfigChange and others. | CONFIRMED | [66][71] |
| Permissions | Modes `default`, `dontAsk`, `acceptEdits`, `bypassPermissions`, `plan`, `auto`; allow/deny rules; `canUseTool` callback for approvals and `AskUserQuestion`. | CONFIRMED | [27] |
| Sandbox | `sandbox` option (`SandboxSettings`, including `failIfUnavailable`). | CONFIRMED | [22] |
| Structured output | `outputFormat` / `output_format` = `{type: "json_schema", schema}`; Zod / Pydantic supported. | CONFIRMED | [71] (structured-outputs page) |
| Limits | `maxTurns`/`max_turns`, `maxBudgetUsd`/`max_budget_usd` (client-side estimate), result subtypes `error_max_turns`, `error_max_budget_usd`. `taskBudget` (API-side token budget) is labelled **Alpha**. No top-level session timeout and no per-subagent wall-clock deadline exist. | CONFIRMED / PREVIEW (taskBudget) | [22][24][26] |
| File checkpointing | `rewindFiles()` / `rewind_files()`; restores files edited via file tools, not files changed only by Bash. | CONFIRMED | [71] (file-checkpointing page) |
| MCP | stdio / HTTP / SSE servers plus in-process `type: "sdk"` servers (only an SDK host can register these). | CONFIRMED | [56] |
| Usage / rate-limit messages | `SDKRateLimitEvent` (`rate_limit_event`) and `SDKUsageReport` (experimental) — see section 3. | CONFIRMED / PREVIEW | [22] |
| Docs' auth guidance | Quickstart tells you to set `ANTHROPIC_API_KEY`. Agent SDK use is stated to be governed by the Commercial Terms. | CONFIRMED | [13][14] |

---

## 2. Subscription compatibility and rules (most important section)

### 2.1 What the key support article says (article 15036540, page dated 2026-10-30)

The article "Use the Claude Agent SDK with your Claude plan" currently consists of **only two update notes** [1]:

1. **Update 2026-10-07 (paraphrase):** Max, Ultra and Team plans now include monthly API credits. They cover the Claude API, Claude Managed Agents, and the Agent SDK and `claude -p` *when run with an API key from the linked Claude Console organization*. Nothing changes for the plan itself: when you are signed in with your Claude plan, the Agent SDK and `claude -p` "still draw from your subscription limits".
2. **Update 2026-06-15 (paraphrase):** the previously announced changes to Agent SDK usage are paused; for now nothing has changed, and Agent SDK, `claude -p` and third-party app usage continue to draw from subscription limits.

There is no other body text: no credit table, no FAQ, no statement about cron/daemons. **CONFIRMED** [1].

### 2.2 Timeline of the policy

| Date | Event | Label | Ref |
|---|---|---|---|
| 2026-05-13 | Anthropic announced that from 2026-06-15 programmatic usage (Agent SDK, `claude -p`, GitHub Actions, third-party apps) would move to a separate monthly credit (reported as $20 Pro / $100 Max 5x / $200 Max 20x) billed at API rates. | COMMUNITY (press; the official article no longer contains this text) | [69] |
| 2026-06-15 | Change paused; usage keeps drawing from subscription limits. | CONFIRMED | [1] |
| 2026-10-07 | Monthly API credits for Max/Ultra/Team introduced. The FAQ says this is **not** the June "Agent SDK credit", which "isn't available" (paraphrase). | CONFIRMED | [1][2] |
| "For now" | The June note says "for now", so the paused change could return. No date is given. | CONFIRMED wording; future UNVERIFIED | [1] |

### 2.3 Two separate pools on a Max/Ultra plan

| Pool | Size | What draws from it | What happens at zero | Ref |
|---|---|---|---|---|
| **Plan usage limits** (subscription) | Not published in tokens. Max = 5x Pro per five hours and per week; Ultra = 10x Pro per week, no five-hour limit when verified. Separate weekly Fable limit (up to 50% of weekly). | Everything signed in with the plan: claude.ai chat, Claude Code interactive, `claude -p`, Agent SDK, background sessions, cloud sessions, cloud scheduled tasks, Remote Control sessions, Claude Duet, Cowork, GitHub Action runs using a subscription token. | Requests are blocked until reset, unless **usage credits** (pay-as-you-go at API rates) are enabled and funded. | [1][3][4][5][8][31][32][38] |
| **Monthly API credits** | Max $100, Ultra $200 per billing cycle; no rollover; must be claimed by linking one Claude Console organization (after seven days on the plan; no card needed). | Claude API (Messages, Batches), Console Playground, Managed Agents, and Agent SDK / `claude -p` **when authenticated with an API key from the linked Console org**. | If the Console org has no purchased credits or auto-reload, API requests stop until next cycle; usage is "never charged to your Claude plan" (paraphrase). | [2] |

Explicitly **not** covered by monthly API credits: interactive Claude Code (terminal, IDE, desktop, web), usage credits/overage in Claude apps, cloud-provider usage, linked-billing third-party apps, and runs started by the Claude Code GitHub Action, an IDE extension or the desktop app (those count as Claude Code usage even with `-p`). **CONFIRMED** [2].

### 2.4 Is unattended (cron / launchd / daemon) use on a personal subscription permitted?

**Explicitly allowed or officially documented**

| Statement | Label | Ref |
|---|---|---|
| When signed in with a Claude plan, Agent SDK and `claude -p` usage draw from subscription limits (i.e. this is a recognised, supported billing path, not a loophole). | CONFIRMED | [1][2] |
| `claude setup-token` creates a one-year OAuth token for "CI pipelines, scripts, or other environments where interactive browser login isn't available" (paraphrase); it authenticates with the subscription and requires Pro/Max/Ultra/Team/Enterprise. Set as `CLAUDE_CODE_OAUTH_TOKEN`. | CONFIRMED | [17] |
| The headless docs describe unattended use directly: `--permission-prompts none` is for when nobody is available, "for example in a scheduled job"; `CLAUDE_CODE_RETRY_WATCHDOG` is for "unattended sessions such as CI jobs" (paraphrases). | CONFIRMED | [15][18] |
| GitHub Actions may authenticate with a subscription token (`CLAUDE_CODE_OAUTH_TOKEN`) on Pro/Max/Ultra/Team/Enterprise. | CONFIRMED | [40] |
| An end user may sign in to the **unmodified** Claude Code binary with their own subscription, including where a platform hosts Claude Code for them. | CONFIRMED | [12] |
| First-party scheduling features run unattended on the subscription by design: cloud scheduled tasks, Desktop local scheduled tasks, `/loop`, background sessions, Remote Control server mode. | CONFIRMED | [32][33][34][38][30] |

**Explicitly prohibited or restricted**

| Statement | Label | Ref |
|---|---|---|
| Consumer Terms §3: you may not access the Services through automated or non-human means (bot, script, or otherwise) **except** via an Anthropic API key or where Anthropic otherwise explicitly permits it. | CONFIRMED | [10] |
| Consumer Terms §2: no sharing of account login, API key or credentials; the account may not be made available to anyone else. | CONFIRMED | [10] |
| Consumer Terms §3: no reselling the Services; no building competing products/models; no crawling/scraping of the Services beyond what the Terms permit. | CONFIRMED | [10] |
| Consumer Terms §3 also prohibits relying on the Services to buy or sell securities or to give/receive advice about securities and other financial products. (Flagged because it is relevant to any workload that touches trading.) | CONFIRMED | [10] |
| Usage Policy ("Do Not Abuse Our Platform"): no reselling, proxying or otherwise providing access to Claude through unauthorized means, including services that route requests through consumer subscriptions or misrepresent the product or client being used. Also: no multiple accounts to circumvent guardrails, no ban evasion. | CONFIRMED | [11] |
| Claude Code legal page: OAuth authentication is intended exclusively for plan purchasers and designed to support ordinary use of Claude Code and other native Anthropic applications. Developers building products or services (including with the Agent SDK) should use API-key auth. Third-party developers may not offer claude.ai login in their apps, may not route requests through Free/Pro/Max/Ultra credentials on behalf of their users, and may not collect, store or intermediate claude.ai credentials or session tokens. Anthropic may enforce without prior notice. | CONFIRMED | [12] |
| Agent SDK docs: unless previously approved, third-party developers may not offer claude.ai login or rate limits for their products, including agents built on the Agent SDK. | CONFIRMED | [13][14] |
| Advertised Pro/Max/Ultra limits "assume ordinary, individual usage of Claude Code and the Agent SDK" (paraphrase). Anthropic may adjust limits at its discretion and does not guarantee uninterrupted service. | CONFIRMED | [3][4][8][12] |
| Linked billing (third-party apps billing a customer's Console org) cannot be linked to subscription plans. | CONFIRMED | [73] |

**Ambiguous / unresolved**

| Question | Why it is ambiguous | Label |
|---|---|---|
| Is a 24/7 personal daemon that runs `claude -p` on a schedule "ordinary, individual usage"? | No source defines "ordinary". The docs document scripted and scheduled-job use on subscription tokens, which is evidence that scripting per se is contemplated; no source states a volume, concurrency, or duty-cycle threshold. | UNVERIFIED |
| Does the Consumer Terms "automated means" clause apply to `claude -p` under OAuth? | The clause has an "otherwise explicitly permit" carve-out; the official docs for `setup-token`, `-p`, and scheduled tasks are plausibly that permission, but no page says so in those words. | UNVERIFIED |
| Is using the **Agent SDK library** (not just the `claude` CLI) with a personal subscription login for one's own work endorsed? | The support articles say such usage draws from plan limits when signed in with the plan [1][2] and the legal page names "the Agent SDK" in "ordinary, individual usage" [12]; but the SDK quickstart only documents API-key auth and the SDK is licensed under the Commercial Terms [13][14]. No explicit yes/no for a single-user personal tool. | UNVERIFIED |
| Is a personal relay in which **another vendor's assistant** originates requests that are then executed by Claude Code on the subscriber's own subscription acceptable? | The Usage Policy bans services that "route requests through consumer subscriptions" [11] and the legal page bans third-party products routing through plan credentials "on behalf of their users" [12]. Both are written about products serving other users; a single-user, own-account bridge is not addressed. | UNVERIFIED |
| Will the paused June change return, and in what form? | "For now" wording only. | UNVERIFIED |
| Legal page offers a contact route for "questions about permitted authentication methods for your use case" (sales contact). | This is the only official path found for getting a definitive answer. | CONFIRMED [12] |

### 2.5 Practical auth facts that affect unattended subscription use

| Fact | Label | Ref |
|---|---|---|
| Credential precedence (first match wins): cloud-provider flags → `ANTHROPIC_AUTH_TOKEN` → `ANTHROPIC_API_KEY` → `apiKeyHelper` → `CLAUDE_CODE_OAUTH_TOKEN` → Anthropic profile/federation → subscription OAuth from `/login`. In `-p` mode an `ANTHROPIC_API_KEY` in the environment is **always used when present** (API billing instead of subscription). | CONFIRMED | [17][5] |
| A stored `/login` has an end date and **using Claude Code does not extend it**. `claude auth status --text` shows a "Sign-in ends" line (v2.1.318+); `-p` prints a stderr warning when under 10 days remain; after expiry requests fail with a login-expired error until an interactive `/login`. The actual lifetime of a stored login is not stated in the pages read. | CONFIRMED (behaviour); lifetime UNVERIFIED | [17] |
| `claude setup-token` tokens last one year but carry only the `user:inference` scope: they **cannot** start Remote Control, cannot fetch claude.ai connectors, and do not get the structured `/usage` report. | CONFIRMED | [17][22][30] |
| On macOS credentials live in the Keychain; if the Keychain rejects the write (for example locked in an SSH session) Claude Code falls back to `~/.claude/.credentials.json` (mode 0600). | CONFIRMED | [17] |
| `claude auth status --json` on the local CLI returns keys including `loggedIn`, `authMethod`, `apiProvider`, `loginExpiresAt`. (In the sandboxed shell used for this research it reported not logged in, so subscription-specific fields could not be observed.) | CONFIRMED (keys observed locally) | [68] |
| Cloud sessions always use subscription credentials; API-key env vars there do not override. Remote Control, cloud sessions, cloud scheduled tasks, Desktop, MCP events and mobile access all require a claude.ai sign-in and are unreachable with a Console API key. | CONFIRMED | [17][60] |

---

## 3. Usage limits and observability

### 3.1 The limits

| Item | Detail | Label | Ref |
|---|---|---|---|
| Five-hour session limit | Starts with the first message, resets in full five hours later. Applies to Pro and Max; **not to verified Ultra accounts**. | CONFIRMED | [4][8] |
| Weekly limits | One all-model weekly limit plus (Max/Ultra) a separate weekly Fable limit. Reset at a fixed day/time assigned to the account, independent of when you start using it. Usage counts against session and weekly allowances simultaneously. | CONFIRMED | [3][8][18] |
| Fable | On Max/Ultra, Fable is included up to 50% of the weekly limit and consumes limits faster than other models; beyond that it needs usage credits or a model switch. On Pro, Fable is usage-credits only. | CONFIRMED | [7] |
| Model-family limits | Error text exists for per-family limits ("Opus limit", "Sonnet limit"); switching family keeps you working. | CONFIRMED | [18] |
| Shared across surfaces | claude.ai, Claude Code, Desktop, Duet all count against the same limits (Duet's proactive work counts toward weekly but not five-hour). | CONFIRMED | [8] |
| Absolute sizes | No token/message numbers are published; only multiples of Pro. Anthropic may change limits and add other caps at its discretion. | CONFIRMED (absence) | [3][4][8] |
| Wrap-up allowance | When the five-hour limit is hit mid-response Claude Code may briefly keep going to finish the step; small, capped, counted toward weekly; rolling out gradually. | CONFIRMED | [5] |
| Limit resets | Occasional one-time "limit reset" grants that can be redeemed in Settings > Usage. | CONFIRMED | [9] |

### 3.2 Usage credits ("extra usage" / overage) and how to avoid surprise charges

| Fact | Label | Ref |
|---|---|---|
| Usage credits are **opt-in**: a toggle in claude.ai Settings > Usage, requiring a payment method and a purchase of credits. When enabled, hitting any plan limit switches requests to pay-as-you-go at standard API rates until the monthly spend limit is reached or the balance runs out with auto-reload off. | CONFIRMED | [6] |
| Controls: monthly spend cap ("Adjust limit", or "Set to unlimited"), optional auto-reload (web only), usage alerts. Disabling the toggle returns you to included usage only. | CONFIRMED | [6] |
| Credits bought on or after 2026-12-07 generally expire 12 months after purchase; purchases are non-refundable (with listed exceptions). | CONFIRMED | [6] |
| **In `-p` mode and in Agent SDK apps that do not show the prompt, Claude Code never asks for the Fable usage-credits consent; a Fable request that would bill to usage credits is billed without asking.** (Interactive sessions show a consent prompt.) | CONFIRMED | [21] |
| An `ANTHROPIC_API_KEY` in the environment silently diverts `-p` runs to API billing. To keep Claude Code on the plan only: log out, log in with plan credentials only, do not add Console credentials, decline the API-credit option when offered. | CONFIRMED | [5][17] |
| Console auto-reload is a separate Console setting and only matters if you chose to use API credits. | CONFIRMED | [5] |
| Monthly API credits (section 2.3) stop at zero unless the Console org has purchased credits or auto-reload; no card is required to use them. | CONFIRMED | [2] |
| Other things that can bill to usage credits: fast mode; 1M-context variants on plans where that is an entitlement via usage credits. | CONFIRMED (existence); exact Ultra entitlements UNVERIFIED | [18][20] |
| Auto mode classifier checks are being moved server-side at no separate charge; sessions behind a gateway may still pay for client-side classifier requests as token usage. | CONFIRMED | [50] |
| **Summary of the documented levers for "no surprise charges":** (a) leave Usage credits off in Settings > Usage, or set a low monthly spend limit with auto-reload off; (b) keep `ANTHROPIC_API_KEY`/`ANTHROPIC_AUTH_TOKEN` out of the environment of subscription-authenticated jobs; (c) if using the monthly API credits, keep the linked Console org without purchased credits and with auto-reload off. Whether (a) alone makes a headless Fable request fail cleanly rather than bill was not tested. | CONFIRMED levers; end-to-end behaviour UNVERIFIED | [2][5][6][21] |

### 3.3 Reading remaining capacity and reset times

| # | Method | What it yields | Documented? | Ref |
|---|---|---|---|---|
| 1 | claude.ai **Settings > Usage** | Session bar, weekly bars, reset time, usage-credit spend | Official; not programmatic | [3][8] |
| 2 | `/usage` in an interactive session (aliases `/cost`, `/stats`) | Plan usage bars, reset times, breakdown and recommendations, usage-credits row. The underlying usage request can itself be rate limited; last-known data is cached for up to 60 minutes. | Official | [20][72] |
| 3 | **Status line JSON** (stdin to a status-line script) | `rate_limits.five_hour.used_percentage`, `rate_limits.five_hour.resets_at`, `rate_limits.seven_day.used_percentage`, `rate_limits.seven_day.resets_at` (epoch seconds). Only for Pro/Max/Ultra, only after the session's first API response; each window may be absent. | Official. Whether a status line runs in `-p` mode: UNVERIFIED (it is an interactive UI feature) | [19] |
| 4 | **`/usage` sent as a prompt** to `-p` / Agent SDK | Arrives as an assistant message; SDK ≥ 0.3.273 attaches `usage_report` (`SDKUsageReport`): `rate_limits.limits[]` with `kind` (`session`, `weekly_all`, `weekly_scoped`), `percent`, `resets_at` (ISO 8601), `scope`, `severity`, `is_active`; and `extra_usage` (`is_enabled`, `monthly_limit`, `used_credits`, `utilization`). Requires a claude.ai credential with the `user:profile` scope — **not** available with a `setup-token` token. | Official but labelled **experimental** (shape may change). Whether sending `/usage` consumes model usage: UNVERIFIED (not run) | [22] |
| 5 | **`rate_limit_event`** message in the SDK stream | `rate_limit_info.status` ∈ `allowed|allowed_warning|rejected`, `resetsAt`, `utilization`, `overageEnabled`, and on credits-required rejections `errorCode: "credits_required"`, `canUserPurchaseCredits`, `hasChargeableSavedPaymentMethod`. | Official (TS SDK reference). Presence in raw CLI `stream-json` output is implied by the shared message types; not tested | [22] |
| 6 | **`system/api_retry`** event in `stream-json` | `error: "rate_limit"`, `error_status`, `retry_delay_ms`; with `CLAUDE_CODE_RETRY_WATCHDOG=1`, `usage_limit.resets_at` (epoch seconds) and `rate_limit_type` (e.g. `seven_day`). Needs v2.1.348+. | Official | [15][18] |
| 7 | **Result / assistant error shape** when a limit ends a run | `is_error: true` (subtype may still be `success`); assistant message error category `rate_limit` (429 against quota) vs `overloaded`/`server_error` (529). Human-readable texts follow the pattern `You've hit your session limit · resets 3:45pm`, `You've hit your weekly limit · resets Mon 12:00am`, plus Opus/Sonnet variants and spend-limit variants. A separate text marks server throttling unrelated to plan quota. | Official | [15][18][22] |
| 8 | **Retry-watchdog env vars** | `CLAUDE_CODE_RETRY_WATCHDOG=1` keeps retrying 429/529; `..._MAX_USAGE_LIMIT_WAIT_MS` caps how long a request waits for a plan limit reset (fails immediately if the reset is further away); `..._USAGE_LIMIT_RECHECK_MS` polls for an early lift; `CLAUDE_CODE_MAX_RETRIES` (default 10). The watchdog stops on spend-limit and exhausted-credit 429s. | Official | [18] |
| 9 | Interactive **automatic continue** | An interactive subscription session waits and resumes after the reset (v2.1.234+), up to three consecutive continuations; not started in `-p`. Related Notification-hook types: `quota_auto_resume_fired`, `quota_auto_resume_stale`, `quota_auto_resume_disabled`. | Official | [65][66] |
| 10 | `claude auth status --text/--json`; SDK result `credential_expires_at` | Login expiry (not quota). | Official | [17][22] |
| 11 | Response headers | Docs mention unified quota headers (`anthropic-ratelimit-unified-*`, e.g. `-overage-status`, `-representative-claim`) as what distinguishes a real plan limit from a transient throttle. Not documented as a user-facing interface. | Mentioned officially; not an interface | [18] |
| 12 | `GET https://api.anthropic.com/api/oauth/usage` with the Claude Code OAuth bearer token | Third-party tools report `five_hour` / `seven_day` objects with `utilization` and `resets_at`, plus newer per-model and `extra_usage` fields. | **Undocumented — COMMUNITY.** Calling it from non-Anthropic code uses the subscription OAuth token outside Claude Code, which sits in tension with the legal page's statement on what OAuth is intended for [12]. | [70] |
| 13 | OpenTelemetry export | Token/cost/session metrics; not remaining quota. | Official (page not read in depth) | [60][71] |

---

## 4. External triggering and remote control

### 4.1 Ways an external process can start, message, or resume a session

| Mechanism | Start new | Message existing | Runs where | Auth needed | Label | Ref |
|---|---|---|---|---|---|---|
| `claude -p "<prompt>"` (cron/launchd/subprocess) | Yes | Via `--resume <id>` / `--continue` (new process, same conversation) | Local | Subscription login, `setup-token`, or API key | CONFIRMED | [15] |
| Long-lived `claude -p --input-format stream-json --output-format stream-json` or SDK streaming input | Yes | Yes — write more user messages to stdin while it runs | Local | Same | CONFIRMED | [24][68] |
| `claude --bg "<prompt>"`; `claude --bg --resume <session-id>`; `claude attach/logs/stop/respawn`; `claude agents --json` | Yes | Continue by resume; inspect state via JSON | Local supervisor | Stored credentials | PREVIEW | [38][68] |
| Cross-session messaging inbox socket | No | Yes. Each session (including `-p`, not `--bare`) binds a per-user Unix domain socket; path shown in `/status` ("Peer address") and exported as `CLAUDE_CODE_MESSAGING_SOCKET`, with `CLAUDE_CODE_MESSAGING_TOKEN`. Docs explicitly mention a script or hook posting into a session. Messages from outside the session's own child processes go through inbound controls (`crossSessionInbound`: `accept`/`hold`/`refuse`; default-held messages expire after `dialogExpiry`, five minutes). Plain text only; throttled; queue of 50. | Local, never via Anthropic servers | — | CONFIRMED (v2.1.224+). Full wire format beyond the optional auth line was not read: UNVERIFIED | [37] |
| Claude-to-Claude messaging across machines / cloud (`SendMessage`, `ListAgents`, `/list-agents`) | No | Yes, between your own sessions; cross-machine delivery goes through Anthropic servers over Remote Control | Any | claude.ai sign-in + Remote Control | CONFIRMED | [37] |
| **Channels** (`--channels plugin:<name>@<marketplace>`) | No | Yes — an MCP server pushes events (chat messages, webhooks) into a running session; two-way reply tool; optional **permission relay** so approvals can be answered remotely | Local CLI session that must stay open | claude.ai login or Console API key | **PREVIEW (research preview)**. Official plugins: Telegram, Discord, iMessage (need Bun). During preview only allowlisted plugins load; a self-built channel needs `--dangerously-load-development-channels`. Flags are hidden from `--help`. Available on Pro/Max/Ultra without admin enablement. | [35][36][60] |
| **MCP events** | No | Claude subscribes to server events and starts working when one arrives | Local **interactive** terminal session only | Pro/Max/Ultra claude.ai sign-in | **PREVIEW (public beta)**, v2.1.345+ | [56] |
| **Remote Control** | Yes, from phone/browser, if `claude remote-control` (server mode) or the Desktop app is running in a folder | Yes, from claude.ai/code or the Claude mobile app | Local machine; outbound HTTPS only, **no inbound ports** | Full claude.ai `/login` (not API key, not `setup-token`) | CONFIRMED | [30] |
| **Cloud sessions** (`claude --cloud "<task>"`, claude.ai/code, mobile) | Yes | `claude -p "<msg>" --cloud <session-id>` queues a message and exits (`--output-format json` returns `{ok, session_id, url}`); `--teleport` pulls a cloud session into the terminal (one-way) | Anthropic-managed VM, fresh clone or uploaded bundle | claude.ai subscription | CONFIRMED | [31] |
| **Cloud scheduled tasks** (formerly routines; `/schedule`, claude.ai/code/routines) | Schedule (cron, min interval 1 hour; one-off), **API trigger**, **GitHub event trigger** | Runs are sessions you can open and steer | Anthropic cloud | claude.ai subscription | **PREVIEW (research preview)** | [32] |
| Cloud task **API trigger** | `POST https://api.anthropic.com/v1/claude_code/routines/<trigger-id>/fire` with a per-task bearer token; optional freeform `text` payload delivered as labelled untrusted data; returns a session URL. Ships under beta header `experimental-cc-routine-2026-04-01`. Token can only be created/rotated on the web. Stated as claude.ai-only, not part of the Claude Platform API. | — | Anthropic cloud | Per-task token | PREVIEW | [32] |
| **Desktop local scheduled tasks** | Yes, on a schedule (1 minute minimum when Claude sets it, 1 hour in forms); optional per-run worktree; one catch-up run for misses within seven days | — | Local machine, **only while the Desktop app is open and the computer is awake** | Desktop sign-in | CONFIRMED | [33] |
| `/loop` and cron tools inside a session (`CronCreate/List/Delete`) | Re-runs prompts in an open session; min 1 minute; max 50 tasks per session; recurring tasks expire after 30 days; restored on `--resume` with exceptions | — | Local session | — | CONFIRMED | [34] |
| `/goal` | Keeps a session taking turns until a model-judged completion condition is met | — | Local session | — | CONFIRMED | [47] |
| GitHub Actions (`anthropics/claude-code-action`) | `@claude` mentions and workflow triggers | — | GitHub runner | API key or subscription token | CONFIRMED | [40] |
| Slack — **Claude Tag** | `@Claude` in Slack starts work in an ephemeral cloud sandbox | Thread replies | Anthropic cloud | **Team and Enterprise only; not available on Free/Pro/Max/Ultra** | CONFIRMED | [41] |
| Deep links `claude-cli://` | Opens a terminal session with cwd and a **pre-filled prompt that is not sent until Enter** | — | Local | — | CONFIRMED | [42] |
| Projects (claude.ai/code) | One coordinating conversation that starts parallel threads (cloud sessions, or on your computer via Remote Control when asked) | Yes, from web/desktop/mobile | Cloud by default | Paid plans; gradual rollout with waitlist on Pro/Max/Ultra | **PREVIEW (public beta)** | [43][46] |

### 4.2 Remote Control details

| Fact | Label | Ref |
|---|---|---|
| Start with `claude remote-control` (server mode), `claude --remote-control [name]`, or `/remote-control` inside a session. Server mode: default capacity 32 concurrent sessions, `--spawn same-dir|worktree|session`. | CONFIRMED | [30][68] |
| First run asks for a one-time confirmation and workspace trust; when stdin/stdout is not a TTY it cannot ask and exits with a "workspace not trusted" error. | CONFIRMED | [30] |
| Server mode exits after roughly 10 minutes without network. Sessions it served can be brought back for about four hours after the server stops. The local process must keep running (docs suggest tmux/screen over SSH). | CONFIRMED | [30] |
| A Remote Control session that outlives the stored login disconnects until you sign in again. | CONFIRMED | [17] |
| Optional "Trusted Devices" requirement for viewing/steering sessions. | CONFIRMED | [30] |
| The mobile app's Code tab lists cloud sessions, projects, and Remote Control sessions/devices; attachments from the phone are downloaded to the local machine. | CONFIRMED | [39] |
| **Push notifications:** with Remote Control active Claude can push to the phone when a long task finishes or a decision is needed, or when asked in the prompt. Two `/config` toggles ("Push when Claude decides", "Push when actions required"); no per-event configuration. | CONFIRMED | [30][39] |

### 4.3 Cloud scheduled task limits

| Limit | Value | Ref |
|---|---|---|
| Minimum schedule interval | 1 hour (more frequent cron expressions are rejected); five-field cron in UTC unless a `CRON_TZ=` prefix | [32] |
| Scheduled runs | 100 per hour per account (excess waits) | [32] |
| Run now / API fires / re-run of one-off | 30 per hour per task; 100 per hour per account for each of Run-now and API fires | [32] |
| Quota | Draws down subscription usage like interactive sessions | [32] |
| Environment | Fresh clone in Anthropic cloud; default network is a limited allowlist (custom domains or full access configurable); connectors are claude.ai connectors, **not** locally configured MCP servers; permission prompts default to auto mode | [32][33] |
| Reachability of a private tailnet from a cloud run | Not addressed in docs. Inference: a server with no public endpoint is not reachable from Anthropic's cloud. | UNVERIFIED |

---

## 5. Built-in orchestration features

| Feature | What it is | Status | Ref |
|---|---|---|---|
| **Subagents** | Workers inside one session with their own context; custom definitions in `.claude/agents/` or `--agents`; foreground/background; forked subagents (`/subtask`); optional `isolation: worktree`; nesting depth default 3; per-subagent `maxTurns`, model, tools; optional per-subagent persistent memory. | GA | [28][43][67] |
| **Agent view / background sessions** | `claude agents`, `claude --bg`; supervisor-hosted sessions with state JSON; each in its own worktree before editing. | Research preview | [38] |
| **Agent teams** | Lead + teammate sessions with a shared task list and inter-agent messaging. Disabled by default; enable with `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`; known limitations around resume, coordination, shutdown; no worktree isolation between teammates. | Experimental | [44] |
| **Dynamic workflows** | A JavaScript script (written by Claude, rerunnable) that orchestrates many subagents in the background and cross-checks results; `/workflows` lists runs. Available on all paid plans (opt-in toggle on Pro). | GA per docs | [45] |
| **Projects** | Ongoing coordinating conversation that spawns parallel threads (cloud sessions) sharing repos, instructions and memory. | Public beta, gradual rollout | [46] |
| **Cross-session messaging** | Claude lists and messages your other sessions (local socket; cross-machine via Remote Control). | GA (v2.1.224+) | [37] |
| **`/batch`** | Bundled skill that splits one large change into 5–30 worktree-isolated subagents. | GA | [43] |
| **Plan mode** | Read/explore then present a plan for approval; `opusplan` alias uses Opus for planning and Sonnet for execution. | GA | [21][49] |
| **Task lists** | `/tasks` lists background items; Task tools give teams a shared list; hook events `TaskCreated`/`TaskCompleted`; SDK todo tracking page exists. | GA (details not read in depth) | [43][66][71] |
| **`/loop`** | Interval or self-paced re-prompting within a session. | GA | [34] |
| **`/goal`** | Model-evaluated completion condition keeps the session working turn after turn; clears when met, judged impossible, or on a user-fixable error. | GA | [47] |
| **Stop hooks** | Script- or prompt-based decision on whether the session may stop (a documented way to build verify loops). | GA | [47][66] |
| **Checkpoints / rewind** | Automatic per-prompt checkpoints of files edited by file tools (100 most recent per session, snapshots kept about 30 days by default); `/rewind` restores code and/or conversation. Files changed only by Bash are not tracked. | GA | [48] |
| **Auto mode** | Classifier model reviews actions instead of prompting; blocks actions judged risky (beyond the request, unrecognised infrastructure, following hostile content). All plans/providers; needs Opus/Sonnet 4.6+, Haiku 5.5, or Fable. Falls back after repeated blocks. Docs state it "does not guarantee safety" (paraphrase) and is not an isolation boundary. From 2027-02-16 requires v2.1.345+ with server-side classifier review. `claude auto-mode config|defaults|critique|reset` inspect the rules. | GA | [49][50][68] |
| **Scheduled tasks** | Cloud (preview), Desktop local, `/loop` — see section 4. | Mixed | [32][33][34] |
| **Hooks** | Deterministic enforcement points (docs: use a PreToolUse hook to block an action regardless of what Claude decides). | GA | [51][66] |

---

## 6. Memory

| Layer | Facts | Label | Ref |
|---|---|---|---|
| **CLAUDE.md hierarchy** | Scopes: managed policy (`/Library/Application Support/ClaudeCode/CLAUDE.md` on macOS), user (`~/.claude/CLAUDE.md`), project (`./CLAUDE.md` or `./.claude/CLAUDE.md`), local (`./CLAUDE.local.md`). Files in the cwd and its ancestors load at launch and are concatenated (closest last); subdirectory files load on demand. `@` imports; `.claude/rules/*.md` with optional `paths` scoping; `~/.claude/rules/`. `AGENTS.md` is supported. Guidance: under 200 lines per file. Treated as context, not enforced configuration. | CONFIRMED | [51] |
| **Auto memory** | On by default in local sessions. Stored per project at `~/.claude/projects/<project>/memory/` (shared across worktrees of the same repo); `MEMORY.md` index (first 200 lines or 25 KB loaded at start) plus topic files read on demand; types `user`, `feedback`, `project`, `reference`. Configurable via `autoMemoryEnabled`, `autoMemoryDirectory`, `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`. Excluded from the transcript retention sweep. In background sessions and in sessions started by another Claude Code session the toggle cannot be turned back on. Machine-local plain files. `--bare` skips it. | CONFIRMED | [51][15] |
| **Session transcripts** | JSONL under `~/.claude/projects/`; deleted after `cleanupPeriodDays` (30 days by default). | CONFIRMED | [25][48] |
| **API memory tool** | Client-side tool on the Claude API: Claude issues file operations under a `/memories` prefix and **your application executes and stores them**. Status "stable" on the Claude API and cloud platforms; supported on current models. It is an API feature, separate from Claude Code auto memory and from claude.ai memory. | CONFIRMED | [52] |
| **claude.ai memory** | On by default for Free/Pro/Max/Ultra. Saved as individual topics as you chat; background review merges/links notes on paid individual plans; automatic retrieval of relevant memory rolling out on Pro/Max/Ultra (not in projects, Cowork tasks, incognito). Shared between Chat and cloud Cowork. | CONFIRMED | [53] |
| **claude.ai chat search** | Paid plans; RAG tool call; scope is all non-project chats, or within a single project. | CONFIRMED | [53] |
| **claude.ai Projects (chat)** | Project knowledge uses retrieval; project chats are searched only within that project. | CONFIRMED | [8][53] |
| **Export of claude.ai memory** | Settings > Your Claude > Export gives a .zip of Markdown files (web/Desktop). Manual, UI-driven. | CONFIRMED | [54] |
| **Import into claude.ai memory** | Paste-text import flow; labelled experimental; biased toward work-related content. Also editable by telling Claude or via the memory panel. | PREVIEW | [54] |
| **Export of chat history** | Settings > Privacy > Export data (web/Desktop only); download link emailed, expires in 24 hours; includes conversations, memory, Duet chats/notes/scheduled tasks; excludes uploaded files. Manual, not an API. | CONFIRMED | [55] |
| **API to read/write claude.ai chats or memory** | None found for individual plans in any page read. A Compliance API is listed as Enterprise-only. The Claude Code tool list includes one that reads/writes "the claude.ai Project attached to the session" (seen in the TS SDK reference; availability on individual plans not checked). | UNVERIFIED (absence) / CONFIRMED (Enterprise-only Compliance API) | [22][60] |
| **Bridge between Claude Code and claude.ai memory** | No documented sync between Claude Code auto memory and claude.ai memory was found. Claude Duet uses the claude.ai account's memory, skills and connectors. | UNVERIFIED (absence) / CONFIRMED (Duet) | [63] |

---

## 7. MCP

### 7.1 Claude Code as MCP client

| Fact | Label | Ref |
|---|---|---|
| Transports: **HTTP** (streamable-http; recommended for remote), **stdio** (local), **SSE** (deprecated), **WebSocket** (`type: "ws"`, header auth only, JSON config only). | CONFIRMED | [56][68] |
| Commands: `claude mcp add|add-json|add-from-claude-desktop|get|list|login|logout|remove|reset-project-choices|serve`. Scopes: local, project (`.mcp.json`, requires approval in interactive sessions), user. | CONFIRMED | [56][68] |
| Auth: OAuth for remote HTTP servers (`claude mcp login`, fixed callback port, pre-configured client credentials, scope restriction, metadata override), static headers, `headersHelper` for dynamic headers. | CONFIRMED | [56] |
| Automatic reconnection, dynamic `list_changed`, tool search / deferral, MCP resources, prompts as commands, elicitation, long-running MCP tasks, output limits. | CONFIRMED (section headings; details not all read) | [56] |
| claude.ai connectors are automatically available in Claude Code when logged in with a claude.ai account (not with `setup-token`); can be disabled. | CONFIRMED | [17][56] |
| MCP servers, command hooks and plugin monitors run as separate **unsandboxed** host processes under the built-in Bash sandbox. | CONFIRMED | [59] |

### 7.2 Claude Code as an MCP server

| Fact | Label | Ref |
|---|---|---|
| `claude mcp serve` starts a **stdio** MCP server exposing Claude Code's tools (file read/edit, Bash, etc.) to another MCP client such as Claude Desktop. Options: `--debug`, `--verbose`. | CONFIRMED | [56][68] |
| It exposes tools only; the client is responsible for user confirmation of tool calls. It is not documented as exposing an "ask the Claude Code agent" endpoint. | CONFIRMED (first part); UNVERIFIED (no agent-level tool found) | [56] |

### 7.3 claude.ai custom connectors (remote MCP)

| Fact | Label | Ref |
|---|---|---|
| Available on Free (one connector), Pro, Max, Ultra, Team, Enterprise; in Claude web, Cowork, Desktop and mobile. | CONFIRMED | [57] |
| **The connection originates from Anthropic's cloud, not from the user's device, on every client.** The server must be reachable over the public internet from Anthropic's IP ranges on port 443; URLs with other ports are not supported; servers behind a VPN/private network/firewall will not connect. Allowlisting Anthropic's published IP ranges is the documented alternative. | CONFIRMED | [57] |
| MCP tunnels (outbound-only) exist but are Enterprise-only, by request. | CONFIRMED | [57] |
| Sign-in methods: OAuth (Claude's own client via CIMD, dynamic client registration, or your own client with redirect `https://claude.ai/api/mcp/auth_callback`), API key header, or none. | CONFIRMED | [57] |
| Local MCP servers in `claude_desktop_config.json` are a separate mechanism that uses the local network and are not available in claude.ai web or cloud Cowork. | CONFIRMED | [57] |
| Consequence for a tailnet-only server: unreachable by claude.ai connectors (web/mobile) as-is; reachable by Claude Code running on a tailnet machine and by Desktop local MCP. | UNVERIFIED (inference from the above) | — |

---

## 8. Security

### 8.1 Controls available

| Control | Facts | Label | Ref |
|---|---|---|---|
| Permission modes | `default`/manual, `acceptEdits`, `plan`, `auto`, `dontAsk`, `bypassPermissions`. Deny rules apply in every mode including bypass. Protected and critical paths get extra handling. `auto`/`bypassPermissions` set in a project's `.claude/settings*.json` do not take effect. | CONFIRMED | [49] |
| Headless defaults | `-p`/SDK start in manual mode; calls needing approval are denied unless covered by allow rules, a hook, `canUseTool`, or a permission-prompt tool. `dontAsk` is documented for locked-down CI. | CONFIRMED | [15][49] |
| `--restricted` | Strips command-running tools and WebFetch, ignores non-managed settings, confines file tools. | CONFIRMED | [68] |
| Built-in Bash sandbox | Seatbelt on macOS (no extra packages), bubblewrap on Linux; filesystem + network isolation for Bash/Monitor commands only. Since v2.1.341 hides common credential locations by default. Docs state someone who controls the commands (for example via a malicious repo) can get around it, and that it is **not sufficient on its own for fully unattended runs**. | CONFIRMED | [15][59] |
| Sandbox runtime (`@anthropic-ai/sandbox-runtime`, `srt claude`) | Wraps the whole Claude Code process (file tools, MCP servers, hooks) in Seatbelt/bubblewrap; denies network and most writes by default; always denies writes to `.git/hooks`, `.mcp.json`, `.claude/commands`, `.claude/agents`, shell startup files. | PREVIEW ("beta research preview") | [59] |
| Containers / VM / dev container / cloud session | Documented as the boundary required for `--dangerously-skip-permissions`; recommended as defence in depth for auto mode. | CONFIRMED | [59] |
| Credential handling | Keychain on macOS; secure-deployment guide describes a proxy pattern that injects credentials outside the agent boundary. | CONFIRMED (proxy pattern: headings only) | [17][29][58] |
| Hooks | PreToolUse hooks can block deterministically; `PermissionRequest` hooks can approve/deny. | CONFIRMED | [15][51] |
| WebFetch | Most fetches are summarised by a separate model call; Claude sees the summary rather than raw page text. | CONFIRMED | [58] |

### 8.2 Documented risks specific to unattended runs

| Risk | Label | Ref |
|---|---|---|
| `-p` shows no trust dialog and, without `--bare`, executes a repository's hooks and connects its `.mcp.json` servers. | CONFIRMED | [15][58] |
| Any session with network access can leak data it can read; any session with write access can change project code; isolation does not change what is sent to the model. | CONFIRMED | [59] |
| Prompt injection via fetched content, MCP events, and channel messages. Docs warn to subscribe only to trusted event servers; channel plugins gate senders by allowlist/pairing; anyone who can reply through a permission-relay channel can approve tool use. | CONFIRMED | [35][56][58] |
| Cloud task API fire payloads arrive labelled as untrusted data; a leaked per-task token lets the holder start runs and send text. A fired prompt is not treated as live user consent. | CONFIRMED | [32] |
| Auto mode is a per-action classifier, not a guarantee; subagents inheriting `bypassPermissions` get full autonomous access. | CONFIRMED | [27][49][59] |
| Two sessions can exchange thousands of cross-session messages without a human prompt, each consuming usage. | CONFIRMED | [37] |
| Large subagent/workflow fan-outs can exhaust the weekly allowance in one burst. | CONFIRMED | [18] |
| Background sessions on macOS have documented trouble reading Desktop/Documents/Downloads and reaching local-network hosts (TCC-related troubleshooting headings). | CONFIRMED (headings only) | [38] |
| In headless mode Fable requests that require usage credits are billed without a consent prompt. | CONFIRMED | [21] |

### 8.3 Hardening measures the official docs recommend

Run unattended agents inside a container/VM or the sandbox runtime; least privilege on tools (`--allowedTools`, `--tools`, deny rules); `--bare` or explicit `--setting-sources`/`--strict-mcp-config` for scripted runs in untrusted directories; `--permission-prompts none` or `dontAsk` rather than bypass; cap `maxTurns`/budget; keep credentials outside the agent boundary via a proxy; review writable paths after unattended runs; do not pipe untrusted content straight into Claude. **CONFIRMED** [15][26][29][58][59].

---

## 9. Costs

| Plan | Price (US, web) | Usage | Notable inclusions | Ref |
|---|---|---|---|---|
| Free | $0 | Limited per five hours and per week | Chat, memory, one custom connector | [57][61] |
| Pro | $20/month, or $200/year (about $17/month) | Baseline; five-hour + weekly limits | Claude Code, Projects, Duet (region-dependent), cloud sessions, scheduled tasks, Remote Control, channels; Fable only via usage credits; no API credits | [61][62][60] |
| **Max** (formerly Max 5x) | $100/month, monthly billing only | 5x Pro per five hours and per week; separate weekly Fable limit | Fable included up to half the weekly limit; **$100/month API credits**; priority access | [3][61] |
| **Ultra** (formerly Max 20x) | $200/month, monthly billing only | 10x Pro per week; no five-hour limit for verified accounts; separate weekly Fable limit | Everything in Max; **$200/month API credits** | [4][61] |
| Team Standard seat | $25/seat/month, or $20 billed annually | More than Pro | Claude Tag, SSO, admin controls; $20/seat API credits pooled (cap $500) | [2][61] |
| Team Premium seat | $125/seat/month, or $100 billed annually | 5x standard seat; Fable up to 50% weekly | $100/seat API credits pooled (cap $500) | [2][61] |
| Usage credits (overage) | Standard API rates | Optional, on top of any paid plan | — | [6] |

Notes: mobile-store prices may differ; prices exclude tax; plans and prices are subject to change [3][4][61]. Claude Code features are the same on Max and Ultra [60]. API per-token prices were not collected for this report.

---

## 10. Adjacent first-party product worth knowing about: Claude Duet

Included because it overlaps the "phone-first assistant" role. Facts only.

| Fact | Label | Ref |
|---|---|---|
| A message-style proactive assistant (iOS, Android, Mac, web at claude.ai/duet). Left research preview on 2026-12-10; available on Pro/Max/Ultra/Team in supported countries (not EEA/UK/Switzerland). | CONFIRMED | [63][64] |
| Runs on "its own computer in the cloud", uses the claude.ai account's memory, skills and connectors; morning brief, check-ins every few hours, reminders/routines, a shared Tasks tab; designed to ask before important actions but not always (for example scheduled tasks). | CONFIRMED | [63][64] |
| Uses the plan's usage limits (proactive work counts toward the weekly limit). | CONFIRMED | [8][63] |
| Any programmatic interface to Duet, or any link from Duet to a local Claude Code session. | UNVERIFIED (none found) | — |

---

## 11. Open questions not resolved by this research

1. **Definition of "ordinary, individual usage"** — no threshold for unattended volume or concurrency is published; whether a continuously running personal scheduler qualifies is not stated anywhere read [12].
2. **Agent SDK library + personal subscription login** — recognised for billing purposes [1][2], but not explicitly endorsed or forbidden for a single-user personal tool; the SDK docs only show API-key auth [14].
3. **Bridging a non-Anthropic assistant into Claude Code on one's own subscription** — not addressed by the "route requests through consumer subscriptions" language, which is written about services for other users [11][12].
4. **Future of the paused June 2026 change** — "for now" only [1].
5. **Stored `/login` lifetime** — expiry exists and is not extended by use; the duration is not documented in the pages read [17].
6. **Absolute size of weekly limits** and how many tokens "10x Pro" represents — unpublished.
7. **Behaviour of a headless Fable request when usage credits are disabled** — presumably rejected with `credits_required`, but not tested [21][22].
8. **Whether `/usage` as a `-p` prompt consumes any model usage**, and whether `rate_limit_event` is emitted on every turn or only near limits in raw CLI `stream-json` — not tested (no prompts were sent).
9. **Wire format for posting to a session's inbox socket from an arbitrary script** — only the optional auth line was read [37].
10. **Whether the Claude Desktop app's SSH sessions / "connect a computer" features** offer a supported way to drive a headless home server — pages exist (`desktop-ssh`, cloud-sessions "connect a computer") but were not read in depth [31][71].
11. **Verified-Ultra status of the specific account** (decides whether a five-hour window exists at all) — check Settings > Usage [4].
12. **The exact text of the May 2026 announcement** — the primary page has been rewritten; only press reports remain [69].

---

## References (all accessed 2026-12-18)

1. Use the Claude Agent SDK with your Claude plan — https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan
2. Monthly API credits for Max, Ultra, and Team plans — https://support.claude.com/en/articles/17154008-monthly-api-credits-for-max-ultra-and-team-plans
3. What is the Max plan? — https://support.claude.com/en/articles/11049741-what-is-the-max-plan
4. What is the Ultra plan? — https://support.claude.com/en/articles/17728952-what-is-the-ultra-plan
5. Use Claude Code with your Pro, Max, or Ultra plan — https://support.claude.com/en/articles/11145838-use-claude-code-with-your-pro-max-or-ultra-plan
6. Manage usage credits for paid Claude plans — https://support.claude.com/en/articles/12429409-manage-usage-credits-for-paid-claude-plans
7. Claude Fable models on your plan — https://support.claude.com/en/articles/15424964-claude-fable-models-on-your-plan
8. How do usage and length limits work? — https://support.claude.com/en/articles/11647753-how-do-usage-and-length-limits-work
9. What is a limit reset? — https://support.claude.com/en/articles/17007452-what-is-a-limit-reset
10. Consumer Terms of Service (effective 2025-10-08) — https://www.anthropic.com/legal/consumer-terms
11. Usage Policy (effective 2026-12-08) — https://www.anthropic.com/legal/aup
12. Claude Code: Legal and compliance — https://code.claude.com/docs/en/legal-and-compliance
13. Agent SDK overview — https://code.claude.com/docs/en/agent-sdk/overview
14. Agent SDK quickstart — https://code.claude.com/docs/en/agent-sdk/quickstart
15. Run Claude Code programmatically (headless) — https://code.claude.com/docs/en/headless
16. CLI reference — https://code.claude.com/docs/en/cli-reference
17. Authentication — https://code.claude.com/docs/en/authentication
18. Error reference — https://code.claude.com/docs/en/errors
19. Customize your status line — https://code.claude.com/docs/en/statusline
20. Manage costs effectively — https://code.claude.com/docs/en/costs
21. Model configuration — https://code.claude.com/docs/en/model-config
22. Agent SDK reference, TypeScript — https://code.claude.com/docs/en/agent-sdk/typescript
23. Agent SDK reference, Python — https://code.claude.com/docs/en/agent-sdk/python
24. How the agent loop works — https://code.claude.com/docs/en/agent-sdk/agent-loop
25. Work with sessions (SDK) — https://code.claude.com/docs/en/agent-sdk/sessions
26. Hosting the Agent SDK — https://code.claude.com/docs/en/agent-sdk/hosting
27. Configure permissions (SDK) — https://code.claude.com/docs/en/agent-sdk/permissions
28. Subagents in the SDK — https://code.claude.com/docs/en/agent-sdk/subagents
29. Securely deploying AI agents (section headings read only) — https://code.claude.com/docs/en/agent-sdk/secure-deployment
30. Remote Control — https://code.claude.com/docs/en/remote-control
31. Use Claude Code in the cloud — https://code.claude.com/docs/en/claude-code-on-the-web
32. Automate work with scheduled tasks (cloud; formerly routines) — https://code.claude.com/docs/en/routines
33. Schedule recurring tasks in Claude Code Desktop — https://code.claude.com/docs/en/desktop-scheduled-tasks
34. Run prompts on a schedule (`/loop`) — https://code.claude.com/docs/en/scheduled-tasks
35. Push events into a running session with channels — https://code.claude.com/docs/en/channels
36. Channels reference (headings read only) — https://code.claude.com/docs/en/channels-reference
37. Message your other Claude Code sessions — https://code.claude.com/docs/en/cross-session-messaging
38. Manage multiple agents with agent view — https://code.claude.com/docs/en/agent-view
39. Claude Code on mobile — https://code.claude.com/docs/en/mobile
40. Claude Code GitHub Actions — https://code.claude.com/docs/en/github-actions
41. Work with Claude Tag (Slack) — https://claude.com/docs/claude-tag/overview
42. Launch sessions from links — https://code.claude.com/docs/en/deep-links
43. Run agents in parallel — https://code.claude.com/docs/en/agents
44. Orchestrate teams of Claude Code sessions — https://code.claude.com/docs/en/agent-teams
45. Orchestrate subagents at scale with dynamic workflows — https://code.claude.com/docs/en/workflows
46. Let Claude coordinate ongoing work with Projects — https://code.claude.com/docs/en/claude-projects
47. Keep Claude working toward a goal — https://code.claude.com/docs/en/goal
48. Checkpointing — https://code.claude.com/docs/en/checkpointing
49. Choose a permission mode — https://code.claude.com/docs/en/permission-modes
50. Auto mode classifier request charges — https://code.claude.com/docs/en/auto-mode-classifier-billing
51. How Claude remembers your project — https://code.claude.com/docs/en/memory
52. Memory tool (Claude API) — https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool
53. Use Claude's chat search and memory — https://support.claude.com/en/articles/11817273-use-claude-s-chat-search-and-memory-to-build-on-previous-context
54. Import and export your memory from Claude — https://support.claude.com/en/articles/12123587-import-and-export-your-memory-from-claude
55. Export your Claude data — https://support.claude.com/en/articles/9450526-export-your-claude-data
56. Connect Claude Code to tools via MCP — https://code.claude.com/docs/en/mcp
57. Get started with custom connectors using remote MCP — https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp
58. Security — https://code.claude.com/docs/en/security
59. Choose a sandbox environment — https://code.claude.com/docs/en/sandbox-environments
60. Feature availability — https://code.claude.com/docs/en/feature-availability
61. Claude pricing — https://claude.com/pricing
62. What is the Pro plan? — https://support.claude.com/en/articles/8325606-what-is-the-pro-plan
63. Get started with Claude Duet — https://support.claude.com/en/articles/17631495-get-started-with-claude-duet
64. Changelog: Claude Duet out of research preview (2026-12-10) — https://claude.com/changelog/claude-duet-out-of-research-preview
65. Interactive mode (wait for a usage limit to reset) — https://code.claude.com/docs/en/interactive-mode
66. Hooks reference — https://code.claude.com/docs/en/hooks
67. Worktrees — https://code.claude.com/docs/en/worktrees ; Create custom subagents — https://code.claude.com/docs/en/sub-agents
68. Local CLI inspection: `claude --version` (2.1.319), `claude --help`, `claude agents|auth|auto-mode|mcp|setup-token --help`, `claude mcp serve --help`, `claude auth status --json` (key names only). Read-only; run 2026-12-18.
69. Press coverage of the May–June 2026 Agent SDK credit announcement and pause (secondary; seen as search results, the first returned HTTP 403 on direct fetch): https://thenewstack.io/anthropic-pauses-claude-agent-sdk-subscription-change- ; https://www.theregister.com/ai-ml/2026/05/14/anthropic-tosses-agents-into-the-api-billing-pool/5240748 ; https://www.infoworld.com/article/4171274/anthropic-puts-claude-agents-on-a-meter-across-its-subscriptions.html
70. Community sources for the undocumented OAuth usage endpoint (seen as search results): https://docs.rs/crate/claude-usage/0.2.3/source/README.md ; https://github.com/anthropics/claude-code/issues/34348
71. Claude Code documentation index (page list, including pages cited by title only: structured outputs, file checkpointing, todo tracking, monitoring, desktop SSH) — https://code.claude.com/docs/llms.txt
72. Commands reference — https://code.claude.com/docs/en/commands
73. Offer linked billing in your platform — https://support.claude.com/en/articles/18467110-offer-linked-billing-in-your-platform
