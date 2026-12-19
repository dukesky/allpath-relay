# RESOURCE MANAGEMENT

How background work is admitted against paid capacity: what the resources are, what can be observed, what
version 1 does, and what is deliberately left for later.

Evidence base: `research/notes/01-claude-code-and-subscription.md`, `07-…-novelty.md` §5; formulation checked
in `prototype/spike_scheduler_sim/`. Vendor facts are as documented on 2026-12-18 and change often. Revised
after independent review: version 1 was cut down to what the simulation supports.

## 1. What the resources really are

The owner's picture — one $200 plan, mostly unused — is incomplete.

| Pool | Size and window | Draws from it | At zero | Observable as |
|---|---|---|---|---|
| **Claude plan limit** (Ultra) | Weekly, all models; absolute size unpublished. No five-hour window on verified Ultra accounts **[to verify on this account]** | Everything signed in with the plan: chat, interactive Claude Code, headless runs, cloud sessions, the vendor's proactive assistant | Blocked until reset — unless *usage credits* are on, in which case billing starts | Percent used and reset time |
| **Fable sub-limit** | Up to half the weekly limit; consumed faster | Fable requests | Needs usage credits or a model switch. **Headless Fable requests that need credits bill without a prompt** | Same signals, scoped |
| **Monthly API credits** (Ultra: $200) | Per billing cycle, no rollover; must be claimed by linking a Console organisation | API calls and headless runs made with that organisation's key | Stops; never charged to the plan | Console; tokens per call |
| **ChatGPT plan / Codex allowance** | Weekly (plus five-hour on Plus) | Codex runs on the ChatGPT login | Blocked or credits | `/status` |
| **Muse allowance** | Weekly tokens | Muse's own work | — | In-app only |
| **Owner attention** | Minutes per day | Decisions, audits, digests | Work blocks | Logged touches |
| **Execution slots** | One executor session at a time to begin with | Attempts | Queueing | The ledger |
| **Money** | $0 beyond subscriptions unless granted | Compute, credits | Decision required | — |

Two consequences. A second pool — the monthly API credits — expires every month and may not have been
claimed. And the binding constraints are rarely tokens: they are **one execution slot** and the owner's
**attention**. Whether a single serial stream of work can consume a meaningful share of an Ultra week at all
is unknown and is measured in M0.

## 2. Rules that are not optimisation variables

Enforced in code and checked by a start-up self-test that refuses to dispatch background work on failure.
The self-test itself never spends quota.

1. **No surprise spend.** Usage credits read as disabled, or capped at an owner-set amount. No API key in the
   environment of plan-authenticated runs. If the API-credit pool is used, the linked organisation has no
   purchased credits and auto-reload off. No automatic fallback from one pool to a paid one. A run whose
   event stream reports overage enabled is aborted.
2. **Only the unmodified vendor client**, signed in as the owner, on the owner's own work. No third-party
   harness on subscription credentials, no proxying of model access, no undocumented usage endpoints, no
   account pooling.
3. **Background models are pinned** to a non-Fable model unless an explicit budget says otherwise.
4. **Meter-independent backstops.** A maximum number of attempts per day and of executor session-hours per
   week, set by the owner. These hold even when the usage meter is absent, stale or wrong — the inherited
   design's fixed cap was the right idea as a backstop, wrong only as the sole control.
5. **Per-run caps**: turns, wall-clock, no unbudgeted fan-out.
6. **An idle system makes no model calls.** Nothing is generated to fill capacity.
7. **Login and client drift.** The full login expires and is not extended by use: alert at the documented
   warning and define the degraded mode. The client version used for execution is pinned; an upgrade is a
   change that runs a small smoke suite before the pin moves.

**Residual risk, stated plainly.** Scripted and scheduled use of headless mode on a plan login is officially
documented, but plan limits "assume ordinary, individual usage" and nothing defines where an always-on
personal scheduler stops being ordinary. A request *originated by another vendor's assistant* and executed on
the owner's plan is not addressed by any page read. The rules for programmatic use changed repeatedly in 2026
and one change is paused "for now"; the client's headless default is slated to change to a mode that cannot
use the plan login. The recommendation is to ask the vendor in writing through the contact route on its legal
page **before** M1, which requires the owner's go-ahead, and to keep the duty cycle moderate.

## 3. Observing capacity

Only documented signals (`research/notes/01` §3.3):

| Signal | Gives | Caveat |
|---|---|---|
| Rate-limit events in a run's event stream | Status, utilisation, reset time, whether overage is enabled | Emission frequency headless **[to verify]** |
| Retry events with the retry watchdog on | Limit type and reset time at a limit | Needs a recent client |
| Usage report attached to a `/usage` prompt | Per-limit percent, resets, extra-usage status | Experimental; needs the full login; whether it costs usage **[to verify]** |
| Result envelope of every run | Tokens by model | Always available |

Samples are stored as `(pool, percent_used, resets_at, observed_at, source)`. Capacity is modelled in
percentage points of the weekly limit because that is what is observable. A reading that is missing, stale or
from the wrong account means *do not accelerate*; the backstops in §2 still apply.

## 4. Version 1

The simulation (§6) found that what matters is the amount held back for the owner's own use, and that
ordering barely matters at realistic load. Version 1 is therefore small — about one screen of code:

```mermaid
flowchart LR
  A["Ready tasks"] --> B["Eligibility<br/>grants, scope, deps, data and host,<br/>not waiting on the owner"]
  B --> C["Order<br/>owner's project ranking, then oldest first"]
  C --> D{"Admission"}
  D -- "under weekly ceiling AND<br/>above interactive reserve AND<br/>under attempt / session-hour caps" --> G["Dispatch"]
  D -- otherwise --> W["Wait"]
  G --> H["Log candidates, choice, outcome"]
```

- **Ordering.** The owner ranks projects once; tasks inherit the rank; ties go to the oldest. There is no
  value estimate and no score.
- **Weekly background ceiling.** A share of the week's limit the owner sets. Hard.
- **Interactive reserve.** A fixed fraction of the remaining week held back for the owner's own use, replaced
  by a forecast from his history once a few weeks of samples exist. A forecast-based reserve did better than a
  fixed one in the simulation at base load and worse at low load, so the switch is made only on real data.
- **"Should this run at all" is not a number.** Work runs because the owner asked for it or accepted its
  contract. There are no standing generators inventing tasks.

**Modes** are grant rows the owner creates on his authenticated channel; they expire by themselves.

| Mode | Effect | Trigger |
|---|---|---|
| **Normal** | Default ceiling and reserve | — |
| **Autonomous** | Higher ceiling, smaller reserve | The owner says he is busy. The system may *suggest* it after a quiet stretch; it never switches by itself |
| **Maximize(project, until)** | Ceiling up to the owner's maximum, concentrated on one project, small reserve | An explicit grant with an end time |

In Maximize mode the system does more *of what the project's backlog and accepted contracts contain* —
including review, tests, benchmarks and documentation tasks the owner has approved as a batch. It does not
manufacture work when the backlog is empty; it stops and says so.

**Pool and model.** Execution on the plan at a pinned model, escalating on a failed check rather than up
front. System tasks on the API-credit pool where claimed, otherwise tool-less on the plan. Cross-model review
on the other vendor's allowance, only where §5 of `ORCHESTRATION.md` calls for it.

**Resumption.** At a limit, attempts park with their session references; after the reset the pacer
re-validates grants and capacity and resumes them.

## 5. The formal problem, kept for later

At decision time *t* in a week ending at reset *T*: remaining capacity per pool, a backlog of ready tasks, a
forecast of the owner's interactive demand, pending decisions, one or more execution slots. Choose a task and
a pool, or idle.

```
maximise   Σ accepted finished tasks, weighted by the owner's project ranking
           − λ_a · attention minutes   − λ_w · capacity spent on work that never finished
subject to interactive starvation ≈ 0
           extra spend = 0                        (hard)
           authorisations and scopes              (hard)
```

It is an online stochastic knapsack with perishable capacity and a protected class. Three framings fit and
will be familiar from ranking and ads: **revenue management** (hold back a protection level for a high-value
class arriving at random, release it as expiry nears), **budget pacing** (spend against a target curve), and
**ranking** (candidates → eligibility → score → admission). A value-density score of the form
`v̂·p̂/ĉ × urgency` with an unblock bonus is the natural next step **when the backlog regularly exceeds
capacity** — and not before, because at lower load it changed nothing in the model.

No published work on scheduling against consumer subscription quota was found; existing work targets
per-minute API limits. The novelty is in the application and the traces, and it depends on one vendor's
pricing (`research/notes/07`).

## 6. What the simulation showed

`prototype/spike_scheduler_sim/` compares a human-gated baseline (P0), FIFO (P1), value-density greedy (P2),
greedy with a static 30% reserve (P3), and pacing with a shrinking protection level (P4): 200 paired seeds,
four weeks, sensitivity sweep and ablations. **Every parameter is an assumption; nothing below is a forecast.**
The model also assumes three execution slots and a rolling five-hour window, neither of which matches the
recommended deployment. Results were reproduced independently (identical output on re-run).

| Policy | Realised value | Utilisation | Interactive demand starved (units) | Cycle time (h) | Attention (min) |
|---|---|---|---|---|---|
| P0 human-gated | 2563 ±82 | 68% | 483 | 60 | 1104 |
| P1 FIFO, no reserve | 3015 ±76 | 93% | 498 | 15 | 1048 |
| P2 greedy, no reserve | 3027 ±77 | 93% | 498 | 14 | 1049 |
| P3 greedy + static reserve | 2585 ±71 | 82% | 56 | 42 | 866 |
| P4 pacing + protection | 2833 ±81 | 77% | 11 | 17 | 832 |

- **The reserve decides the outcome; the ranking barely matters.** Without a reserve, about a quarter of
  interactive demand is starved. Greedy and FIFO are indistinguishable at base load (+12 ±8).
- **A forecast-based protection level beats a static reserve** at base load (+247 ±41 value, far less
  starvation) and **loses** when load is halved.
- **The burn curve, the aging term and the value floor did not earn their place**: the first two had no
  measurable effect, and the floor lowered realised value, buying only fewer owner touches and a shorter cycle.
- **The advantage over the human-gated baseline rests on the attention assumptions.** On owner-accepted value
  the autonomous policies are level with it (+28 ±53), and doubling assumed owner availability reverses the
  comparison. The model's baseline also uses far more capacity than the owner's real 10–20%.

The central claim of this project — that taking the owner out of the loop yields more finished work — is
therefore something only the M0 baseline and real audits can establish.

## 7. Learning, later

| Stage | Needs | Method |
|---|---|---|
| **Now** | Nothing | §4. Log candidates, the choice and the outcome |
| **When the backlog exceeds capacity for a month** | Per-task cost and outcome records | Value-density ordering; calibrated cost and success lookups |
| **If repeated decisions per context become numerous** | Deliberate randomisation among near-equal choices | A bandit for model routing only |
| **Not planned** | — | Reinforcement learning for scheduling: long horizon, sparse feedback, a population of one |

Off-policy evaluation needs randomised choices; a deterministic policy's logs cannot support it, so nothing
here claims otherwise. Comparisons between policies use fresh paired runs, not replay of old trajectories.

## 8. Reporting

One line in the weekly digest: capacity used, split between the owner's own use and background work; the share
of background capacity that ended in accepted work; the share spent on checking and review; what expired
unused and why.
