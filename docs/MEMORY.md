# MEMORY

The long-term memory design: what is stored, how it gets in, how it is found, how it ages, and how we will know
whether it helps.

Evidence base: `research/notes/04-memory-systems.md`; retrieval mechanics measured in
`prototype/spike_memory_retrieval/`.

## 1. Position

Three results from the research set the direction, and they cut against the instinct to adopt a memory product
or build a sophisticated store:

1. **No independent evidence favours a specialised memory system at this scale.** In independent benchmarks,
   plain BM25 and long-context baselines beat the well-known memory products; vendor leaderboards have been
   audited and found unreliable, with vendors correcting each other's numbers.
2. **Raw storage plus lexical or hybrid search plus an agent that searches iteratively is a credible
   baseline.** The evidence is moderate and comes largely from interested parties; it concerns conversational
   question answering rather than retrieval of typed claims for task context; and under a different tool
   format vector search won about half the comparisons. The fair reading is "differences are small and hybrid
   is probably best" — which still argues against heavy machinery at this scale.
3. **Errors enter at write time.** Automatic extraction loses and invents information; it is useful as an index
   key, dangerous as the only copy.

So: keep sources, store curated knowledge as plain typed files, retrieve simply, let executors search, and
spend the design effort where no product helps — **scope, provenance, epistemic status, lifecycle and
evaluation**. That is also where no public benchmark exists.

## 2. Architecture

```mermaid
flowchart LR
  subgraph Sources["Sources (kept, never rewritten)"]
    EV["Ledger events<br/>attempts, checks, decisions"]
    AR["Artifacts<br/>reports, diffs, results"]
    HO["Hand-offs<br/>from chat surfaces"]
    FB["Owner feedback"]
  end
  subgraph Vault["Vault — git repo of Markdown, one item per file"]
    G["global/"]
    D["domains/‹name›/"]
    P["projects/‹name›/"]
    DEC["…/decisions/"]
    PRC["…/procedures/"]
  end
  IDX[("Derived index<br/>SQLite FTS5 (+ optional vectors)")]
  PROP["Proposals<br/>(typed operations)"]
  CUR["Curator<br/>validate → dedupe → consolidate"]
  PACK["Context pack<br/>per attempt, logged"]

  Sources --> PROP
  PROP --> CUR
  CUR -->|commit| Vault
  Vault --> IDX
  IDX --> PACK
  Sources -.->|episodic search| PACK
  PACK -->|context_refs| EV
```

Two stores, each canonical for one thing:

| Store | Canonical for | Why this form |
|---|---|---|
| **Ledger (SQLite)** — episodic | What happened: every attempt, check, decision, piece of feedback, with artifacts on disk | High volume, append-only, queried by time and task; already exists for orchestration |
| **Vault (Markdown in git)** — semantic and procedural | What is currently believed, preferred, decided and how to do things | Low volume, high value; must be readable and editable by a person and by any agent, diffable, versioned, and intact if every other component disappears |

The index is derived and disposable. Working memory is the context pack built for one attempt.

### Memory types, mapped

| Type in the literature | Here | Lives in |
|---|---|---|
| Episodic | Events, attempts, artifacts, hand-offs | Ledger + files |
| Semantic | Facts, project state, preferences, goals | Vault items |
| Procedural | Playbooks, checklists, agent instructions | Vault `procedures/`; some compiled into project instruction files. Verification profiles are **policy**, not memory: the vault may propose an addition, the owner applies it |
| Working | The context pack and the executor's own session | Ephemeral; the pack's composition is logged |
| Long-term | Vault + ledger | — |

The owner's five layers map onto **scope**, not onto separate systems: *Global*, *Domain* and *Project* are
vault directories; *Task* memory is the ledger; *Decision* memory is a kind of vault item with its own fields.

## 3. Data model

One file per item. Front matter is validated against a schema on every commit.

**Version 1 carries only what it uses:** `id`, `kind`, `scope` (also the directory), `sensitivity`,
`epistemic`, `status`, `supersedes`, `source`, `keywords` and the body. With a few hundred items in the first
months, every further field is a promise of behaviour — bi-temporal queries, review dates, confidence
weighting — and is added when a recorded failure asks for it. The full schema below is the destination, not
the starting point.

```yaml
---
id: mem_01J…                 # stable
kind: fact | preference | decision | procedure | goal | hypothesis | project_state
scope: global | domain:research | project:catchup
sensitivity: normal | restricted          # restricted never leaves its domain
epistemic: stated | observed | inferred | derived   # who says so
status: active | superseded | expired | retracted
confidence: 0.0–1.0                        # for inferred/derived
valid_from: 2026-12-18                     # when it became true in the world
valid_to: null                             # when it stopped being true
recorded_at: 2026-12-18T21:40Z             # when we learned it
review_after: 2027-06-18                   # staleness tripwire
supersedes: [mem_01H…]
source:                                    # provenance, always present
  - {type: owner_statement, ref: event:8812, quote: "少问一些问题"}
  - {type: artifact, ref: sha256:…}
applies_when: "engineering tasks, reversible choices"   # decisions and procedures
keywords: [蒸馏, distillation, 温度, temperature]         # both languages, written at creation
---
Body: one claim, or one decision with context, options considered and rationale.
```

Notes on the fields that carry the design:

- **`epistemic`** answers "how do we distinguish fact, hypothesis, preference and model inference?" by never
  letting them share a label. *stated* = the owner said it (quote and source kept). *observed* = measured in
  the environment (evidence reference required). *inferred* = a model concluded it from behaviour. *derived* =
  consolidated from other items (parents listed). Context packs render the label, so an executor reads
  "(inferred, 0.6)" and weighs it accordingly.
- **Two time axes** (`valid_*` and `recorded_at`), borrowed from temporal-knowledge-graph systems but kept as
  plain columns: enough to answer "what did we believe when that task ran?" and "what is true now?".
- **`supersedes` rather than overwrite.** History stays; the superseded item's status changes. The field shows
  disagreement on overwrite versus invalidate versus accumulate; invalidation with a link is the only choice
  that keeps provenance.
- **Decision items** add `question`, `options`, `chosen`, `rationale`, `applies_when`, and are the precedent
  store used to avoid asking the owner twice.
- **`keywords` in both languages.** The spike's most practical finding was not about tokenisers: ordinary
  queries missed because the fact was stored in Chinese and asked for in English, or the reverse. Writing
  bilingual keys when an item is created is cheap and closes most of that gap without an embedding model.

## 4. Writing memory

### 4.1 Nothing writes the vault directly

Agents, models and surfaces submit **proposals** — typed operations (`add`, `supersede`, `retract`, `confirm`)
with provenance. A **deterministic applier** commits them, and enforces rules no model can talk its way past:

- sensitivity is never lowered and scope never widened by a proposal;
- `stated` requires an event from the owner's authenticated channel — a statement relayed by an assistant
  enters as `stated, unconfirmed`;
- `observed` requires an evidence hash that opens;
- items that steer behaviour — preferences, procedures, decisions, standing instructions — are **inactive
  until the owner confirms them**, whatever their source.

This is the defence against both careless extraction and memory poisoning, which is confirmed and
under-defended in current systems (`research/notes/04` §6).

**The curator arrives in stages.** At first there is no model in this path: proposals wait in a queue, outcomes
of finished tasks are appended mechanically, and the owner's short weekly packet is the curator. A model that
consolidates and proposes merges is added when the queue outgrows that — and then it emits typed operations
for the same applier.

### 4.2 What is worth keeping

A proposal is kept only if it passes all of:

1. **Durable** — likely to matter beyond the task that produced it.
2. **Actionable** — it would change what an agent does or decides.
3. **Not derivable** — not already recorded in the repository, the ledger or an existing item.
4. **Attributable** — has a source that can be opened.

Everything else stays in the episodic ledger, where it remains searchable but does not compete for context.

### 4.3 Sources and their treatment

| Source | Extraction | Enters as |
|---|---|---|
| Owner's explicit statement on his authenticated channel ("remember…", a correction, a decision answer) | Verbatim quote kept | `stated`, active at the stated scope |
| The same, relayed by an assistant such as Muse | Verbatim quote kept | `stated, unconfirmed` — shown in the next packet for one-tap confirmation; cannot become a precedent or a grant before that |
| Task outcome with evidence | Curator summarises the verified result; links the artifact | `observed` |
| Repeated owner behaviour (overrides, edits, rejections) | Curator proposes a pattern | `inferred`, **inactive until confirmed** or seen in ≥2 independent situations; never grants authority |
| Agent's own conclusion during work | Proposal with reasoning | `hypothesis` or `derived`, low confidence |
| Hand-off from a chat surface | The owner triggered it; the summary is stored whole as an episode, and claims extracted from it are proposals | Episode + proposals |
| Content from the web, papers, issues, email | Never a memory source by itself; may be cited as evidence for an `observed` item after verification | — |

### 4.4 Consolidation

The curator runs off-peak (a good use of expiring capacity, budgeted like any task): validate schema, detect
near-duplicates, detect conflicts within a scope, merge confirmations, roll task outcomes up into
`project_state`, and prepare the weekly review packet. Conflicts are not resolved silently:

| Conflict | Resolution |
|---|---|
| Explicit `supersedes` | Newer wins; older marked superseded |
| *stated* versus *inferred* | *stated* wins; inferred item retired |
| Narrower scope versus wider scope | Narrower wins inside its scope ("project rule beats global habit") |
| Two *stated* items, same scope, no link | Both kept, both flagged; asked in the weekly packet only if a task's outcome would differ |
| *observed* versus anything | Evidence wins; the other is marked for review |

### 4.5 Ageing, retraction, deletion

- **Expiry.** Temporary instructions ("this week, spend everything on relay") must carry `valid_to`; they
  expire without anyone remembering to remove them.
- **Staleness.** `review_after` and "not retrieved in N months" put an item in the review packet; unconfirmed
  items decay in ranking, they are not deleted.
- **Retraction.** Marks the item, removes it from the index, and follows `context_refs` forward: every attempt
  that received the item is listed, their derived items are flagged for review, undelivered digests that quote
  it are cancelled. Content already sent to a model provider cannot be recalled, and the system says so.
- **Hard deletion.** Removing content from git history is supported as an explicit, owner-run operation
  (history rewrite plus index rebuild plus backup rotation). It is rare by design; the cost of plain-text
  history is that true erasure takes a deliberate step.

Deletion propagation to derived memories is not documented in any system surveyed; the `context_refs` log is
what makes it possible here.

## 5. Reading memory

### 5.1 Scope and privilege come first

```
allowed(principal, task) = scopes granted to the principal
                         ∩ (task.project ∪ its domain ∪ global)
                         − restricted items outside the task's own domain
```

The filter is applied in SQL before any ranking. A retriever cannot leak what it is never handed. Cross-project
context arrives only through an explicit link on the task or a global/domain item. Each principal's grant is
its own: an assistant used for errands is not granted project memory it does not need; restricted domains
(finance, family) are never sent to an executor unless the task lives in that domain and policy allows the
provider.

### 5.2 Retrieval pipeline (information-retrieval view)

1. **Must-include set** — deterministic, not retrieved: the task contract, active decisions and constraints of
   the project, standing instructions at each scope, unresolved decisions that touch the task. Acceptance
   criteria are never dropped for length.
2. **Candidate generation** — FTS5/BM25 over allowed, active items, with Chinese text segmented so that short
   Chinese terms are searchable (mechanism and measurements in the spike). A dense stage is added only when the
   golden queries show a recall gap that lexical search and query rewriting cannot close; if added, vectors are
   brute-forced in SQLite — a vector index is not needed at this scale.
3. **Ranking** — a transparent linear score: lexical relevance, scope proximity (project > domain > global),
   epistemic weight (stated/observed > derived > inferred), recency with a half-life per kind (state decays
   fast, principles slowly), and confirmation count.
4. **Selection** — de-duplicate, drop superseded, diversify by kind, then fill a token budget greedily by
   score-per-token after the must-include set.
5. **Logging** — the pack's item ids and versions, what was cut and why, are written to `context_refs`.

### 5.3 Push a little, let the agent pull the rest

The pack is deliberately small: the must-include set, a short brief, and an index of what else exists. Where
the executor can reach the control plane it gets a `memory.search` tool restricted to the same allowed scopes;
where it cannot — a vendor cloud session has no path to the tailnet — the pack is all it gets, and is sized
with that in mind. Letting the agent search is a reasonable hedge against an imperfect ranker; the evidence
for it is moderate, not strong. Hits from the episodic store are rendered as quoted data and never join the
must-include set. Pull activity is logged and is itself a signal (§7).

### 5.4 Recommendation-system view

Treat memory items as the catalogue and tasks as the request context. Every pack is an impression; whether an
item was cited by the executor, whether the task verified, and whether the owner later corrected something the
item should have prevented are the feedback. Position and selection bias are real, so the log records what was
shown and in what order from day one — that is what makes later off-policy analysis possible. With tens of
tasks a week this feeds a hand-tuned ranker and a failure list, not a learned model, for a long time.

## 6. Personalisation

Feedback is routed to the place where it will actually take effect:

| The owner's feedback is really… | It becomes | Example |
|---|---|---|
| A style or collaboration preference | Vault `preference` (stated) | "Final reports: short, clear, actionable." |
| A precedent | Vault `decision` with `applies_when` | "For reversible engineering choices, don't ask." |
| A quality bar | A **proposed** line in a verification profile, which is policy and which the owner applies | "Experiment results need a rigorous benchmark" → research profile requires baseline, seeds, interval |
| A way of doing things | Vault `procedure` | "Before proposing an architecture, survey existing projects." |
| A recurring mistake | A **regression case** in the golden suite | The task that went wrong, with the check that catches it |
| Standing guidance for a codebase | The project's agent instruction file | Build and test commands, conventions |
| A statement of what matters | A **ranking feature** for the pacer | "Long-term value over quick wins" → value model weight |
| A grant of authority | A **policy** entry with scope and expiry — owner-approved, never inferred | "This week relay may use all remaining quota." |

Five kinds of statement are kept apart by field, not by guesswork: explicit long-term (`stated`, no `valid_to`),
inferred (`inferred`, inactive until confirmed), temporary (`valid_to` set), project-specific (`scope:
project:*`), global (`scope: global`). The weekly packet shows the owner what the system believes it learned
— a few lines, accept / edit / reject — so that personalisation is auditable rather than ambient.

**The boundary:** learning changes how the system works, never what it may do.

## 7. Evaluation

Detailed metrics are in `EVALUATION.md` §5. In brief: retrieval quality on a private golden query set by
category; pack-level must-include coverage, staleness and token efficiency; downstream repeat-correction rate
and "missing/wrong context" failure share; hygiene tests for leakage (canaries), extraction precision
(sampled) and rot. No public benchmark covers cross-project leakage, per-agent access, provenance or decision
supersession, so the private set is not optional — and is a plausible research contribution in itself.

## 8. Technology comparison

| Option | Verdict here | Reason |
|---|---|---|
| **Markdown in git** | Canonical for curated memory | Durable, human-auditable, portable, versioned; where independent systems have converged |
| **SQLite** | Canonical for episodes; host of the derived index | Transactions, zero operations |
| **Full-text search (FTS5/BM25)** | First-stage retrieval | Strong baseline in independent benchmarks; needs CJK handling |
| **Embeddings** | Deferred, behind an eval gate | Needed for paraphrase; a local model competes for 8 GB; brute force in SQLite suffices when added |
| **Vector database** | Rejected | No index needed below ~100k vectors |
| **Knowledge graph / graph database** | Rejected as storage; the *ideas* (bi-temporal validity, supersession edges) are kept as columns | Operational weight; one popular embedded graph engine was archived this year |
| **PostgreSQL** | Rejected | Nothing here needs it |
| **Event sourcing** | Adopted for the ledger | Rebuildable state, audit, retraction tracing |
| **Memory products (Mem0, Zep, Letta, Cognee…)** | Learn from, do not depend on | Evidence does not favour them at this scale; licences and designs are in flux |
| **basic-memory** (Markdown + SQLite + MCP) | Closest existing fit; not adopted | AGPL-3.0, and it lacks typed claims, validity, extraction policy and per-agent access — the parts that matter here |

## 9. Open problems we are choosing to live with

- Paraphrase recall without a dense stage. The spike's zero on paraphrase queries is true by construction, not
  a measurement of how often real queries are paraphrases; what it did measure — cross-lingual misses on
  ordinary queries — is addressed by bilingual keywords. The spike also did not validate the re-scoring
  weights, and its leak rates are inflated by deliberately planted collisions.
- No ground truth for "the right memory" beyond labelled failures and owner audits.
- Multi-hop selective forgetting is poor in every published system; our mitigation is tracing by reference, not
  semantic unlearning.
- A poisoned source that the owner himself relays ("ChatGPT concluded X") enters as an episode, and its claims
  are proposals labelled by source — reduced, not eliminated.
