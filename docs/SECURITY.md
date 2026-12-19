# SECURITY

Threat model, controls, and what remains exposed. Design only; nothing is deployed.

This document was rewritten after an independent red-team review
(`research/reviews/security-review.md`), whose central finding was that the first draft's isolation claim —
"workers run as a separate unprivileged macOS user on the Air" — was not a design: it depended on privileged
changes to the production host that were not specified, and the control plane itself would have executed
agent-written code. The response is structural: **no tool-using agent and no repository code runs on the
Air.** Evidence base: that review, plus `research/notes/01` §8, `02` §A.9, `03` §1.6, `04` §6.

## 1. Assets

| Asset | Where |
|---|---|
| The production trading service: brokerage credentials, database, strategies | The Air, owner's account |
| Subscription logins and tokens (Claude full login, Console key, ChatGPT login, GitHub token, bot token) | Control plane; some on the Pro |
| The vault, especially restricted domains (finance, family, a child's information) | The Air |
| Project repositories and results | GitHub, local mirrors |
| The ledger and its evidence; policy and grants | The Air |
| The owner's attention and trust | — |
| Employer data | Must never enter |

## 2. Threats

| Source | Scenario |
|---|---|
| **Untrusted content** (web, papers, issues, email, repository files, stored memory) | Prompt injection steers an executor to leak context, alter code, weaken a test, propose follow-up work that carries the injection forward, or write misleading memory |
| **Muse** | It reads hostile content and then acts; on the tailnet it carries the owner's identity; **until 2026-12-19 it held an SSH key with no command restriction into the owner's account on the Air; that key is now bound to a fixed list of commands (`m0/air/`), and the two that start third-party code run in a sandbox** |
| **A wrong but well-meaning agent** | Destructive command, runaway loop, quota burn, false "done" |
| **Supply chain** | Packages, plugins, repository hooks, a self-updating agent binary |
| **The system changing itself** | A change that lowers its bar, widens its reach, or breaks recovery |
| **Poisoned memory** | Fabricated facts or preferences that later steer behaviour or are mistaken for authority |
| **Channels** | A stale or replayed approval; a stolen bot token; comments on GitHub attributed to the owner because a connector wrote them |
| **Vendors** | Training on interactions by default; billing-rule changes; account-standing risk |
| **Operations** | Reboot without recovery; full disk; a restore that silently loses a day of approvals |
| **The owner himself** | Speaking a work-derived idea into a third-party assistant |

Out of scope: an attacker who already has code execution as the owner on the Air — which is exactly why the
Muse key in the second row has to be fixed before anything else.

## 3. Principles

1. **Enforce with structure, not instructions.** Instructions to an agent are advice. The evidence on whether
   prompts restrain misbehaviour is mixed — strict prompts help in some settings and not in others — which is
   reason enough not to depend on them.
2. **No process owned by the owner or by `relay` executes a file a worker could have written.**
3. **Everything read is data.** Authority comes from policy, from grant rows, and from the owner on his
   authenticated channel.
4. **Least privilege, per principal and per attempt.**
5. **Fail closed.** Unparseable verdict: not done. Stale usage reading: do not accelerate. Preflight mismatch:
   adapter offline.
6. **Inference never grants authority.**
7. **Say what is delivered.** Earlier drafts claimed that no session ever combines private data, untrusted
   content and an outbound path. That is not achievable for the work this system exists to do; §4.3 states
   what is done instead.

## 4. Controls

### 4.1 Preconditions before any unattended work

These are not features of relay; they are fixes to the existing environment, and the owner's to make.

| # | Precondition | Why |
|---|---|---|
| P1 | Replace Muse's general SSH key with a forced-command key (`restrict,command=…`) on a low-privilege account; give the trading monitor the same treatment | While it exists, a principal this design treats as untrusted has a shell as the owner |
| P2 | Tailnet policy grants access to named owner *devices*, not to the owner *user*; device approval on, so a re-authenticated assistant node starts with no access | Muse's node is untagged and re-authentication is reported to create a fresh one |
| P3 | relayd runs as its own standard account `relay`; the owner's home on the Air is mode 700; trading logs leave `/tmp` | Otherwise "owner-owned" is not enforced by the operating system |
| P4 | Usage credits confirmed off at the account; no API key in any shell startup file or plist | Turns the worst case from money into lost quota |
| P5 | Training on interactions switched off in Muse and ChatGPT | Default is on |

A start-up self-test (`relay doctor`) checks what it can of these every time and refuses to dispatch on
failure — including an attempt, as the `relay` account, to read canary files planted in the owner's home and
the trading repository.

### 4.2 Execution isolation

| Where | Boundary | Notes |
|---|---|---|
| **Vendor cloud session** | A vendor-managed VM with a fresh clone | The control plane sends a brief and receives commits. It holds no path into the session and the session holds none into the tailnet |
| **Pro worker** (later) | A separate standard account on the Pro; ephemeral home and fresh clone per attempt; its own pinned copy of the agent binary; killed by uid | The Pro holds the SSH key to production, so the same discipline applies there |
| **Dedicated worker box** (optional) | A machine with no credentials and no vault | A real boundary for always-on local execution |
| **The Air** | No executor, no checks, no builds | Only the ledger, the vault, the gateway and tool-less model calls |

Hand-over is by git: a brief committed to a branch, commits coming back. The trusted side reads **git objects
and API responses**, never a worker's working tree; it never runs git inside a directory a worker can write,
never sets `safe.directory`, and never recursively changes ownership or permissions of, or deletes, a
worker-writable tree.

Checks run in CI for GitHub-hosted projects (workflow files are protected paths) or as a separate verify run
in a worker-class environment. relayd parses a result with a strict schema.

System tasks — triage, review, later curation — are **tool-less model calls with a JSON schema**; untrusted
text is passed as delimited data. The cross-model reviewer runs where its login cannot be reached by an
executor, or not at all.

### 4.3 Untrusted content and private data

A literature search needs the web and benefits from project context; code needs dependencies; results are
pushed, mirrored and summarised. So "never all three" fails on day one. What is done instead:

1. **Taint is recorded.** An artifact is marked tainted if any input to its attempt was untrusted. Taint
   propagates along dependencies and into memory proposals and proposed tasks.
2. **Three execution profiles**, enforced by environment configuration and tool lists, not by prompt:

   | Profile | Has | Lacks | Output |
   |---|---|---|---|
   | **Reader** | Web access; the task question and public references | Project memory; repository write access | Tainted data |
   | **Builder** | Project context and code; a pinned package source if granted | Web tools; open network | May read tainted artifacts as quoted data |
   | **Sealed** (restricted domains) | Provider allowed by policy for that domain — default none | Any tainted input; any outbound artifact | Stays local |

3. **Tainted-and-private output leaves only through a narrow gate:** a push to a private repository; text
   rendered by code from fixed fields; or the owner's eyes. Free text written by an executor is never sent as
   an instruction to another assistant.
4. **Restricted domains never go to an executor** unless the task lives in that domain and policy names a
   permitted provider.

What remains: a Builder still reads tainted text and still talks to its model provider, and an injection can
shape code that later leaves. This reduces bandwidth and removes the zero-effort paths. It does not solve
prompt injection, which is an open problem.

### 4.4 Principals and channels

| Principal | Credential | May | May not |
|---|---|---|---|
| **owner** | Telegram user id on relay's own bot; per-device tokens for the CLI | Everything, including grants | — |
| **muse** | Forced-command SSH key | `submit` (tagged as assistant-originated, capped at tier R1, named non-sensitive projects, daily count limit), `status`, read a fixed-field digest | Resolve, approve, confirm, grant; touch relay's own or the trading repository |
| **github-mailbox** | Fine-grained token limited to mailbox and project repositories, excluding relay's own | Deliver proposals; receive fixed-template comments | Resolve anything, whoever appears as author |
| **worker / reviewer** | Per-attempt token, expires with the lease | Fetch its brief, report | Anything outside its task |

**The owner's channel is hardened** because it is the root of authority: decision cards rendered by code from
structured fields (action, exact target, commit hash, amount); each button bound to a decision id, a content
hash and a single-use nonce with a short expiry; the default for any R3 decision is always "do nothing";
approvals older than a short bound are expired rather than replayed after downtime; one poller per token;
the chat id is pinned and the absence of a webhook is asserted each cycle; plain text, previews off. A second
kill path exists that does not depend on Telegram (the CLI over SSH).

### 4.5 Memory integrity

- Models emit typed proposals; a **deterministic applier** enforces: sensitivity is never lowered, scope never
  widened, `stated` requires an event from the owner's authenticated channel, `observed` requires an evidence
  hash that opens.
- Items that steer behaviour — preferences, procedures, decisions, standing instructions — are **inactive
  until the owner confirms them**.
- Search hits from the episodic store are rendered as quoted data and never placed in the must-include set.
- A precedent suppresses a question only by an exact rule id checked in code, and never for tier R2 or above.
- Canary strings in restricted scopes are a tripwire, not a control; the control is that restricted data is
  never on a path an executor can read.

### 4.6 Spend and quota

`RESOURCE_MANAGEMENT.md` §2. In addition: one executor session at a time is enforced by counting, not by
asking the agent; a run whose event stream reports overage enabled is aborted; script tokens are rotated;
after downtime the system recovers state and replays nothing — neither missed schedules nor old approvals.
A previous agent platform on this host replayed overdue jobs and flooded notifications; that failure is
designed out.

### 4.7 Secrets

| Rule | Reason |
|---|---|
| Nothing secret on a command line | Process arguments are visible to every local account |
| Nothing secret in a launchd plist | System-domain plists are world-readable |
| Worker environments built from empty | Inherited environments leak |
| Exact-value scan for every known secret on every outbound byte (push, mirror, digest) | Catches the common accident of a committed environment dump |
| Executor transcripts are per attempt and removed or archived afterwards | They contain everything the agent read |
| The key that approves protected-path changes is kept off the Air | A control-plane compromise must not be able to approve its own changes |
| Backups are pulled by the Pro and encrypted | A push credential from the Air to the Pro would be a path to the machine that holds the production SSH key |

### 4.8 Audit and recovery

- Events are append-only by trigger and hash-chained; the chain head is copied off-host regularly.
- Restore is a procedure, not a file copy: bump all lease epochs, mark in-flight work abandoned, hold outbound
  side effects until the owner confirms, expire pending approvals.
- The heartbeat observer is **off the Air**.
- FileVault stays on; manual recovery after a reboot is accepted. Relay does not alter the trading host's boot
  chain.

## 5. The self-improvement boundary

- relayd's own repository is not a relay project until the release gate exists; until then changes are
  ordinary pull requests on a protected branch, merged by the owner.
- Protected paths include not only policy, the gate and the evaluator but everything that executes or sets the
  bar: dependency manifests and lock files, agent and CI configuration, test configuration, the adapter
  preflight (it is the spend guard), and the review and triage prompts (they are the acceptance bar).
- The gate and the scorer are installed outside the repository; the scorer is a separate process that reads a
  candidate's outputs as data; candidate code is never imported by anything running as `relay` or the owner.
- Any automatic merging is limited to documentation.
- Approvals are signatures made off the Air.

Detail in `SELF_IMPROVEMENT.md`.

## 6. Residual risks

| Risk | Status |
|---|---|
| Prompt injection | Reduced by profiles, taint and tool-less control-plane calls; not solved |
| Exfiltration through the model provider's own API | Cannot be filtered by destination; mitigated only by keeping restricted data away from executors |
| Content sent to providers, Telegram and GitHub | Accepted for non-restricted projects |
| Vendor terms for unattended plan use; account standing | Owner decision; conservative duty cycle; alternative pool |
| Same-family reviewer blind spots | Deterministic evidence, optional cross-model review, owner audit |
| Employer-derived ideas entering by voice | A behavioural rule; triage asks when employer systems are named |
| The Pro as a worker host | Separate account there; it still holds production access |
| A single home, a single site for backups | Accepted for now; noted |
| The consumer terms' prohibition on relying on the service for securities decisions | Finance-domain work stays research and record-keeping, and stays off executors |

## 7. Tests on the real machines

The security review lists eighteen (`research/reviews/security-review.md` §9). Those that still apply after
moving execution off the Air — permissions of the owner's home, what a second account can read and reach, the
forced-command key, the tailnet policy after re-authentication, the Telegram edge cases, GitHub authorship
through connectors, the restore drill — are part of `ROADMAP.md` M0.
