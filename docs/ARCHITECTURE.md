# ARCHITECTURE

Status: recommended design after Phase 1 research **and two independent reviews** that changed it materially
(`research/reviews/`; summary of changes in `CRITICAL_REVIEW.md` Part 3). Nothing here is built except the
spikes under `prototype/`. Vendor facts carry the confidence labels of `research/notes/`; anything not tested
on the owner's real accounts and machines is marked **[to verify]**.

## Glossary

| Term | Meaning |
|---|---|
| **relayd** | The control-plane daemon on the Air. Runs as its own macOS account, `relay`. |
| **ledger** | SQLite: append-only events plus current state of tasks, attempts, checks, decisions, grants. |
| **vault** | Long-term memory: Markdown files in a git repository. |
| **policy** | Static, hand-edited, owner-owned files: ceilings, principals, profiles, protected paths, data registry. |
| **grant** | A row in the ledger conferring scoped, expiring authority; written only from the owner's channel. |
| **pacer** | The part of relayd that decides whether anything should run now, and what. |
| **worker** | Where an executor session runs. Never the Air. |
| **executor** | The vendor's coding agent (Claude Code), unmodified. |
| **checks** | Deterministic verification, run in an environment the control plane does not share. |
| **system task** | A tool-less model call commissioned by relayd: triage, review, later curation. |
| **completion gate** | The code in relayd that decides whether a task is `done`. |
| **release gate** | The procedure that admits a change to relay itself. |

## 1. The shape of the answer

Four findings set the shape:

1. **The execution loop is already built, and it is not ours.** Claude Code ships headless and cloud
   sessions, resumable state, subagents, hooks, scheduling and phone control. The landscape survey judged that
   existing pieces cover most of this owner's needs and that the custom remainder should be small glue, not a
   platform (`research/notes/06` §9). No workflow engine makes an hours-long agent step durable; the session
   plus git does (`research/notes/05`).
2. **Cloud assistants cannot see a private home server, and none exposes its memory** (`research/notes/02`,
   `03`).
3. **An agent's "done" is weak evidence**, and a system allowed to change itself will weaken its own
   measurement if it can reach it (`research/notes/05`, `07`).
4. **The home server cannot safely host execution.** The Air runs a production trading service under the
   owner's account, has 8 GB, a nearly full disk and no unattended reboot recovery. An independent security
   review found that an OS-user boundary on that host is not what the first draft of this design claimed: a
   second account can read most of the owner's home by default, the owner's processes cannot kill another
   user's, the vendor sandbox does not confine the agent's network, and the draft had the control plane itself
   executing agent-written code (`research/reviews/security-review.md`).

So: **a thin control plane on the Air that never runs a tool-using agent and never executes repository code,
with execution rented from environments that are isolated by construction.**

```mermaid
flowchart LR
  subgraph Surfaces["Surfaces"]
    Muse["Muse<br/>files and narrates"]
    TG["Telegram bot<br/>the owner's authenticated channel"]
    CLI["CLI / Shortcut"]
  end

  subgraph Air["MacBook Air — control plane only (account: relay)"]
    GW["Gateway"]
    LED[("Ledger")]
    VAULT[("Vault")]
    PACE["Pacer"]
    GATE["Completion gate"]
    SYS["System tasks<br/>tool-less model calls"]
  end
  POL["Policy<br/>owner-owned, read-only to relay"]

  subgraph Exec["Execution — never on the Air"]
    CS["Vendor cloud sessions<br/>Reader / Builder environments"]
    PRO["MacBook Pro worker<br/>separate account"]
    BOX["Optional dedicated worker box"]
  end
  subgraph Hub["GitHub (private repositories)"]
    BR["Task branches and PRs"]
    CI["CI checks"]
  end

  Muse -->|submit, status| GW
  TG <-->|decisions, digest, audits| GW
  CLI --> GW
  GW --> LED
  POL -.-> GW
  POL -.-> PACE
  LED --> PACE
  VAULT -->|scoped context pack| PACE
  PACE -->|task brief on a branch| BR
  PACE -->|start session| CS
  PACE -.->|lease| PRO
  CS -->|commits| BR
  PRO -->|commits| BR
  BR --> CI
  CI -->|check results| GATE
  BR -->|diff, read as data| SYS
  SYS -->|verdict| GATE
  GATE --> LED
```

## 2. Components

The control plane is one Python process under `launchd`, running as the dedicated standard account `relay`.

| Component | Responsibility | Deliberately does not |
|---|---|---|
| **Gateway** | The only way in. Authenticates a principal by its own credential, applies policy and grants. Verbs: `submit`, `status`, `projects`, `digest`, `ack`, `resolve`, `cancel`, `reroute`, `reprioritise`, `pause`, plus `report` for workers. M1 transport: CLI, local and over SSH. | Trust any role or scope claimed in a request body, a tailnet identity header, or "from localhost". |
| **Ledger** | Append-only events (enforced by triggers, hash-chained) and current-state tables, changed together in one transaction. Holds the `grants` table. | Hold memory content or artifacts. |
| **Vault** | Typed Markdown items in git; derived full-text index. `MEMORY.md`. | Accept direct writes from agents or models. |
| **Policy** | Static ceilings and definitions, owned by the owner's account, read-only to `relay`. | Change at runtime. Dynamic authority is grant rows. |
| **Pacer** | Admission against a hard ceiling and a reserve; ordering by owner-ranked project and age. `RESOURCE_MANAGEMENT.md`. | Estimate value; generate work. |
| **Dispatcher** | Prepares a task brief (contract + context pack) on a branch, starts a session in the right execution environment, tracks it, parks it at a plan limit. | Run an agent locally. |
| **Completion gate** | Reads check results and the review verdict as data; decides `done` or `revise`. `ORCHESTRATION.md` §6. | Build, import or run anything from a repository. |
| **System tasks** | Triage and review as tool-less model calls with a JSON schema; inputs passed as quoted data. | Use tools, browse, or act. |
| **Notifier** | Telegram digest and decision cards rendered by code from structured fields. | Send worker-written free text as instructions. |
| **Watchdog** | Local health check and safe mode; pings an off-host observer whose silence alarm lives elsewhere. | Claim that silence on the Air can alert anyone. |

One rule ties these together and is testable: **no process owned by the owner or by `relay` ever executes a
file that a worker could have written.**

## 3. The unit of work

A **task** carries a contract: goal, acceptance criteria, verification profile, risk tier, data scope, budget,
experiment size class. Contracts are drafted by triage from per-work-type templates and, above a budget
threshold, confirmed by the owner in one line (`ORCHESTRATION.md` §2).

An **attempt** is one executor session on its own branch, in a clone the worker owns. Git commits and a
progress file are the checkpoint. The control plane hands work over as a brief committed to the branch and
takes it back as commits — it reads git objects and API responses, never a worker's working tree.

Iteration is a bounded list of attempts inside a task; dependencies are an acyclic graph between tasks; the
graph for a piece of work is instantiated from a fixed **workflow template** (`ORCHESTRATION.md` §4).

## 4. The reference scenario, drawn honestly

The owner, walking, tells Muse about distilling from a stronger model in week one and decaying the loss weight.

```mermaid
sequenceDiagram
  autonumber
  actor O as Owner (phone)
  participant M as Muse
  participant R as relayd (Air)
  participant T as Telegram
  participant X as Executor (cloud session)
  participant G as GitHub (branch + CI)
  O->>M: spoken idea
  M->>R: submit(text, project if stated)
  R-->>M: task id (instant)
  M-->>O: "Filed."
  R->>R: triage (async): route, work type, contract draft
  R->>T: "Routed to catchup. Contract: … Confirm? [Yes] [Edit]"
  O->>T: Yes
  R->>R: instantiate research workflow template
  par literature note (Reader environment: web, no project memory)
    R->>X: brief
    X->>G: commits
  and experiment plan (Builder environment: project context, no web)
    R->>X: brief
    X->>G: commits
  end
  G-->>R: check results
  R->>R: review verdicts (tool-less, artifact as data)
  R->>X: implement + size-S run on registered public or synthetic data
  X->>G: commits; CI re-runs the small experiment
  R->>T: digest — "plan reviewed; code verified; small-scale run verified: +x with interval. Full-scale run needs compute — decision waiting."
```

**What this delivers and what it does not.** Capture, routing, contract, literature, plan, implementation, a
small-scale experiment with a like-for-like baseline, independent checking and a truthful digest. It does
**not** deliver a full-scale experiment: there is no compute for one. Cloud sessions and the Air have no GPU;
the Pro can run mid-sized work when awake; anything larger is a spend decision. Where real experiments run,
and on what data, is the first question for the owner (`DECISIONS.md`).

Two further cautions from review. The scenario as the owner phrased it names a *production model*: if that is
an employer artefact it cannot enter this system at all, and the only control is the owner's own behaviour —
triage will stop and ask when a submission names employer systems. And a Muse-initiated call from a voice turn
is agent behaviour, not a product feature; it must be tried on a real walk before it is relied on.

## 5. Agent communication

Agents do not talk to each other. They read and write the ledger and the repository.

- A worker receives a brief and returns commits and a manifest. A review receives the contract, the diff and
  check logs and returns a verdict. Nothing else crosses.
- MCP is offered to local agents that speak it when a client needs it; it cannot wake an idle client or reach
  a person, so it is not the notification path. A2A-style protocols solve cross-organisation discovery and
  trust and are not used.
- Inside one executor session the agent may use its own subagents for read-heavy work. Writes within a task
  stay single-threaded.

## 6. Deployment

```mermaid
flowchart TB
  subgraph Tailnet["Private tailnet — no public exposure"]
    subgraph AirBox["MacBook Air (always on)"]
      R["relayd — account: relay<br/>ledger, vault, gateway, pacer<br/>tool-less model calls only"]
      TR["AllPath Trade (production)<br/>account: owner — untouched"]
    end
    Pro["MacBook Pro<br/>dev; worker under a separate account;<br/>pulls backups; heartbeat observer"]
    Phone["iPhone"]
    MuseVM["Muse cloud VM<br/>(untagged, carries the owner's tailnet identity —<br/>restricted by a forced-command key, not trusted)"]
  end
  Cloud["Vendor cloud sessions"]
  GHc["GitHub private repositories + CI"]
  WorkMac["Work laptop — not on the tailnet, no credential"]

  Phone --> R
  MuseVM -->|"forced command: submit/status only"| R
  R -->|outbound only| GHc
  R -->|outbound only| Cloud
  Cloud --> GHc
  Pro --> GHc
  WorkMac -. no path .- R
```

### Where execution runs

| Option | What it is | Cost | Verdict |
|---|---|---|---|
| **Vendor cloud sessions** | Executor in a vendor-managed VM on a fresh clone; two configured environments — *Reader* (open network, no private context) and *Builder* (project context, restricted network) | Draws on the same plan limits; repository must be on GitHub; no restricted domains; no GPU; some features are previews | **Default** for GitHub-hosted projects. Unattended driving from a daemon **[to verify]** |
| **MacBook Pro worker** | A pull-loop under a separate standard account on the Pro; fresh clone per attempt | Runs only while the Pro is awake; the same account discipline applies there | For local-only projects and mid-sized experiments (M2) |
| **Dedicated worker box** | A small always-on machine on the tailnet holding no credentials and no vault | A one-off purchase and a second host to patch | The option if always-on local execution proves worth a fixed cost — an owner decision |
| **Workers on the Air** | The first draft of this design | Root-level changes to the production host (accounts, home permissions, packet filter, quota volume, a privileged reaper), ongoing drift, shared memory and disk | **Not recommended.** Defensible only after all critical findings are fixed and tested, and only while the trading service is paper-only |

### Where checks run

For GitHub-hosted projects: CI on the task branch. Workflow files are protected paths; a change to them is a
finding. For Pro-local projects: a separate *verify* run under the worker-class account in a fresh clone. In
both cases relayd consumes a result with a strict schema and compares hashes.

### The Air itself

| Concern | Position |
|---|---|
| Separation from trading | relayd runs as its own account. Recommended, as the owner's change to his own host: owner's home set to mode 700; trading logs out of `/tmp`. The trading repository is never a relay project. relay uses its own Python toolchain and never touches Homebrew. |
| Memory and CPU | The control plane is small. No agent sessions on the Air. Background QoS for relayd. |
| Reboot | Keep FileVault on and accept manual recovery; relay does not change the trading host's boot chain. An **off-host** heartbeat observer (the Pro when awake, plus one external check) raises the alarm, because a dead machine cannot report its own silence. |
| Disk | A capped data directory for relay; retention limits; alarm on the main volume's free space. |
| Backups | The Pro *pulls* encrypted snapshots (ledger via the Backup API, vault, policy, artifacts index); after any restore: bump lease epochs, abandon in-flight work, hold outbound side effects until the owner confirms. |
| Work laptop | Not on the tailnet, holds no token; relay has no ingest tool for work contexts. |

## 7. Alternatives considered

| | Design | For | Against | Verdict |
|---|---|---|---|---|
| **A0+** | **Vendor-native plus glue.** Phone → cloud session on a repository → pull request → CI → merge on the phone; a backlog file; a vault repository; a stop hook running checks; a 50-line script refusing to start background work above a usage ceiling | Nearly free; vendor-maintained; close to what relay does for a single GitHub-hosted project | No cross-vendor capture, no queue across projects, no completion gate outside the executor's reach, no per-principal scopes | **Run it first, with thresholds fixed in advance** (`ROADMAP.md` M0). If the thresholds are not met, stop here |
| **A1** | **Thin ledger and dispatcher** (this document) | Adds exactly what A0+ lacks; data stays with the owner | Custom code to own; depends on vendor session behaviour and plan terms | Recommended **only if** M0 says so |
| **A2** | **The inherited v0.3 design**: file inbox, tool-less executor writing text, six calls a day | Never executes agent code on the trading host; honest status language; authorisation as data | Does not remove the owner from the loop; transport invents its own security problems; value arrives last | Not built — but several of its positions are restored (`CRITICAL_REVIEW.md`) |
| **A3** | Framework stack: agent framework + workflow engine + memory product + vector database | Familiar parts | Wraps a complete agent in a second one; engines add nothing for hour-long steps; evidence does not favour memory products at this scale | Rejected |
| **A4** | Adopt a personal-agent platform, or grow the owner's `allpath-agent` into the hub | Gateways, cron, memory included | Generic loop, API billing, large attack surface | Rejected as hub |
| **A5** | GitHub as the whole ledger | Connectors, protection rules and a phone app for free | Not local; cannot hold restricted domains or enforce pacing | Adopted in part: branches, CI and pull requests carry execution and evidence for projects that live there |

## 8. Reaching cloud assistants

Read strictly, "no public exposure" excludes any tunnel that delivers internet-originated requests to the Air.

| Path | For | Status |
|---|---|---|
| Tailnet SSH with a forced-command key | Muse | General SSH from Muse to the Air works today; the restricted form **[to verify]** |
| **GitHub issue in a private mailbox repository**, polled outbound | ChatGPT, dots | A **candidate**: no research note examined whether these assistants' connectors can create issues in a private repository. Ten-minute test in M0 |
| Vendor outbound tunnel for a custom MCP server | ChatGPT | Eligibility on personal plans unresolved **[to verify]** |
| Email to a polled mailbox, authenticated sender | Any assistant that can send mail | Fallback |
| Manual paste | Always | Last resort |

Whatever arrives through GitHub or email is treated as coming from that channel's principal regardless of the
author shown, enters as a proposal, and can never resolve a decision.

## 9. Technology choices

| Area | Choice | Why |
|---|---|---|
| Language | Python 3.12+, `uv`, relay's own toolchain under its own account | Owner's working language; no shared toolchain with production |
| State | SQLite, WAL, `synchronous=FULL`, single writer, Backup API | One file; documented durability |
| Memory | Markdown with front matter in git; derived FTS5 index with CJK bigrams | Durable, readable, versioned; evidence does not favour heavier stores |
| Execution | Unmodified vendor agent in vendor cloud sessions or on a non-production worker | Isolation by construction; the only plan-compatible path |
| System model calls | Tool-less, schema-constrained; the included API-credit pool, or tool-less headless CLI on the plan | No agent on the Air |
| Interfaces | CLI over SSH first; HTTP and MCP when a client needs them | One transport until a second is required |
| Owner channel | Relay's own Telegram bot, long-poll, outbound only | Works without VPN; buttons; separate from the trading service's bot |
| Service management | `launchd` daemon with `UserName=relay`; explicit `ProcessType` | Native; separate account |

## 10. Trade-offs accepted

- **No always-on local execution at the start.** Work on local-only projects waits for the Pro. This is the
  price of not running agents beside the trading service.
- **Execution projects depend on GitHub and vendor cloud sessions.** Ledger, vault and policy stay local, and
  every repository has a full local mirror, but the working loop for those projects is not local-first.
- **Dependence on the vendor's terms and features.** Plan rules changed several times in 2026; cloud-session
  automation is partly preview. Adapter boundary, a second pool and a second executor reduce this; they do
  not remove it.
- **Lexical retrieval first; polling rather than push; no dashboard.**
- **Small sample sizes.** One serial stream of work means single-digit tasks a day. Most statistical
  comparisons will be inconclusive, and the design says so rather than building machinery to pretend otherwise.

## 11. Size budget

"Thin" is a commitment, not a description: **M1 must fit in about 3,000 lines of code, and work stops for a
design review if it passes 4,000.** The kernel spike alone is about 800 lines; the gateway, adapters, gate and
bot must fit in the remainder.
