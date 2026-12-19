# VISION

## The problem, restated

The owner is a senior ML engineer with a full-time job, a family, and more worthwhile projects than hours. He
pays for several AI products. Four things go wrong today:

1. **He is the feedback loop.** An agent does a step, waits for him, he is busy for a week, the project sits —
   although most of the remaining work needed no human judgment.
2. **Context lives in silos.** Each product keeps its own history and memory; he is the courier between them and
   the only index of who is doing what.
3. **Paid capacity expires unused.** In busy weeks 80–90% of a flat-rate subscription goes unused while a
   backlog of valuable work waits.
4. **Nothing accumulates in a place he owns.** Preferences, decisions and results are scattered across vendors.

These are one problem seen four ways: *there is no durable place, owned by him, that holds the work and its
context and keeps it moving when he is not looking.*

## What allpath-relay is

**A personal work ledger for AI agents.** It holds the backlog, the memory, the evidence and the rules; it hands
well-specified work to capable agents; it refuses to call anything done without evidence; and it spends the
owner's attention as carefully as it spends his quota.

Concretely, one small always-on service that:

- accepts ideas and tasks from any surface (a phone assistant, a chat bot, a CLI, another agent);
- attaches the right project memory and turns each request into a task with a definition of done;
- dispatches it to an execution agent working in an environment isolated from the owner's own machines'
  secrets — never on the home server itself — within explicit budgets;
- gates completion on objective evidence and an independent check;
- queues the few questions that genuinely need the owner, each with a recommendation and a default, without
  stopping unrelated work;
- paces background work against subscription limits so interactive use is never starved and nothing is run
  merely to use quota;
- records what was learned — facts, decisions, preferences, failures — in formats that outlive any vendor;
- measures itself, and over time improves itself inside a boundary only the owner can move.

## What it is not

It is not another chat assistant, not an agent framework, and not a replacement for the execution agents. The
agents are getting better every quarter without our help; the ledger around them is the part nobody else will
build for this owner.

## Positioning

The owner's working description was "an open-source, local-first memory and orchestration infrastructure for
personal AI agents." After surveying the field (`RESEARCH.md`) the recommended positioning is narrower:

> **An open-source, local-first work ledger that lets one person run AI agents unattended — with owned memory,
> evidence-gated completion, and attention-aware scheduling.**

"Memory infrastructure" and "agent orchestration" are both crowded and both in the path of the platform
vendors. What is not well served is the combination a single busy person needs: *don't make me the bottleneck,
don't lie to me about what is done, don't waste what I pay for, and let me keep everything.* See
`CRITICAL_REVIEW.md` for the reasoning and the risks of this bet.

## Who it is for

- **Now:** the owner. One person, a handful of devices, a dozen projects.
- **If open-sourced:** individual heavy users of coding agents on flat-rate plans who run several projects and
  are comfortable with a terminal and a home server or always-on laptop. Not teams, not enterprises, not
  non-technical users — each of those is a different product.

## Design principles

1. **Evidence over assertion.** An agent saying "done" is an event, not a state. State changes on evidence from
   the real environment that someone else can re-check.
2. **Attention is the scarcest resource.** Every interruption has a cost. Batch, recommend, default, and never
   let one unanswered question stop unrelated work.
3. **Thin control plane, strong executors.** Own state, memory, policy, budgets and evidence. Rent the
   reasoning loop from whichever agent is best this year.
4. **Owned, plain, portable data.** Markdown and SQLite on the owner's disk. Any component can be replaced
   without losing history.
5. **Scope before retrieval, least privilege always.** An agent sees what the task needs and nothing from
   domains it was not granted. What the system infers about the owner may change how it works, never what it is
   allowed to do.
6. **Every integration is optional.** Vendors change terms and remove features. Each surface and executor sits
   behind an adapter with a manual fallback; the ledger keeps working with any subset.
7. **Boring technology.** One process, one database file, the OS's own service manager. Maintenance cost is a
   design input, not an afterthought.
8. **Measured like an ML system.** Baselines, held-out sets, paired comparisons, guardrail metrics. No claim of
   improvement without a number and an interval.
9. **No make-work.** Using quota is a means. Work runs because the owner asked for it or accepted its contract,
   never because capacity is about to expire.
10. **A boundary the system cannot move.** Authorisation, budgets, acceptance thresholds and the evaluation
    harness are owned by the human and sit outside anything an agent can write.

## Long-term vision

A stranger looking at the system in two years should see: a memory vault that reads like a well-kept engineering
notebook of one person's projects and principles; a ledger in which every finished item links to its evidence; a
weekly rhythm in which the owner spends minutes steering and agents spend hours doing; a record of the system's
own changes, each with the experiment that justified it; and the freedom to swap any model or product
underneath without starting over.

## Non-goals

- A general-purpose workflow engine, a multi-tenant service, or team collaboration features.
- Fully offline inference. Data is stored locally; selected context is sent to model providers.
- Reading or scraping other products' chat histories or memories outside what their owners officially expose.
- Circumventing any provider's usage limits or terms, pooling accounts, or automatic fallback to paid APIs.
- Autonomous money movement, external publishing, or sending messages to other people without an explicit,
  scoped grant.
- Any handling of employer data. The work laptop is outside the system by construction.
- Maximising token consumption.
