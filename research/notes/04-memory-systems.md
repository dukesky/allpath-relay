# 04 — Long-Term Memory Systems for a Single-User, Multi-Agent Memory Layer

Research date: 2026-12-18. Scope: evidence and trade-offs for a personal, user-owned memory layer (tens of thousands of items, one writer service, 8 GB M1 Mac, SQLite preferred). Recommendations appear only in paragraphs headed "Inference".

## How to read this report

| Label | Meaning |
|---|---|
| **[C] CONFIRMED** | Read in a primary source opened during this session (paper, official docs, README, LICENSE file, GitHub API). Reference number given. |
| **[V] VENDOR-REPORTED** | A number or capability claimed by the party that benefits from it. I confirmed that the vendor says it, not that it is true. |
| **[R] COMMUNITY-REPORTED** | Third-party articles, competitor write-ups, or a search-engine excerpt of a page that was not opened. A lead, not a fact. |
| **[U] UNVERIFIED** | From prior knowledge or inference; not checked against a source this session. |

Caveats on method:

- Web pages were read through a fetch tool that returns a model-generated extraction of the page, not raw text. Numbers quoted from long pages (paper tables in particular) passed through that extraction. arXiv titles, authors and abstracts were read directly from the arXiv API and are the most reliable items here.
- Repository licence, stars, last-push date and open-issue counts come from the GitHub REST API on 2026-12-18 [101]; LICENSE files were also read directly where noted.
- A benchmark score reported by the system's own vendor is always **[V]**, even when I read it in a peer-reviewed paper by that vendor.
- Paragraphs headed "Inference" are my reasoning, not sourced facts.

---

## 1. Decision-relevant findings in brief

1. **No independent evidence shows that a specialised memory product beats simple baselines at this scale.** In the one broad independent academic comparison read (MemoryAgentBench), plain BM25 scored 41.5 overall against 24.0 for Zep, 21.1 for Mem0 and 20.6 for Cognee, and long-context models led all four competencies. **[C]** [43] Salesforce's ConvoMem found full-context at 70–82% against 30–45% for Mem0 on histories under 150 conversations. **[C]** [44] Both evaluated 2025-era versions of those products.
2. **Vendor leaderboards are not trustworthy as a selection tool.** LoCoMo has a documented 6.4% answer-key error rate and a judge that accepted 62.81% of deliberately vague wrong answers; published vendor scores now sit at or near the 93.57% ceiling that audit computed. **[C]** [47][48] Zep and Mem0 each published a correction of the other's number. **[C]** [13][14]
3. **Lossless raw storage plus lexical or hybrid search plus an agent that searches iteratively is a strong, cheap baseline.** Sources: Letta's filesystem result [6], a 2026 grep-versus-vector study [49], GrepMem [50], MemMachine [33], and LongMemEval's own finding that fact extraction loses information [42]. None of these is a like-for-like proof; see §3.4.
4. **Write-time LLM extraction is where errors enter.** HaluMem localises hallucinations to extraction and update stages. **[C]** [46] Mem0 moved in April 2026 from ADD/UPDATE/DELETE/NOOP to single-pass ADD-only extraction. **[C]** [1][2]
5. **The requirements that matter most here are not measured by any public benchmark I found**: per-agent least privilege, cross-project leakage, provenance, decision supersession, deletion propagation. AIM/MUMBench (multi-user visibility) is the closest. **[C]** [92] A private eval set is needed (§5.6).
6. **Persistent memory is a confirmed attack surface.** 2026 papers report high write-success rates for poisoned memories and show that prompt-injection defences do not cover it. **[C]** [85][86][87]

---

## 2. Systems

### 2.1 Architecture, storage, extraction, retrieval

| System | Architecture (as documented) | Storage backend | Extraction / update | Retrieval |
|---|---|---|---|---|
| **Mem0** | Memory layer with user / session / agent scopes; entity linking. **[C]** [1] | Library default: local Qdrant at `/tmp/qdrant` plus SQLite history at `~/.mem0/history.db`; self-hosted server: Postgres + pgvector. **[C]** [3] Graph variant in the 2025 paper used Neo4j. **[C]** [2] | 2025 paper: LLM extracts candidate facts from a rolling summary + last 10 messages, then chooses ADD / UPDATE / DELETE / NOOP against the top-10 similar memories. **[C]** [2] Since April 2026: single-pass, ADD-only, "memories accumulate rather than being overwritten". **[C]** [1] | Semantic + BM25 + entity matching run in parallel and fused; temporal ranking. **[C]** [1] |
| **OpenMemory (Mem0)** | Local MCP memory server with UI. **[U]** | **[U]** | **[U]** | **[U]** Status unclear: `openmemory/README.md` on `main` returned 404 and the docs page at the old path no longer mentions it (2026-12-18). |
| **Letta / MemGPT** | MemGPT: OS-style hierarchy; the agent itself moves data between in-context core memory and external conversational / archival stores via tools. **[C]** [6][9] Current product is **Letta Code**; the V1 API server is retired to an `archive` branch. **[C]** [4] Memory is now **MemFS / Context Repositories**: git-backed Markdown files, a `system/` directory pinned into the prompt, frontmatter descriptions, file tree always in the system prompt. **[C]** [5][7] | Git repository of Markdown cloned locally; Letta Cloud or `letta backend local`. **[C]** [5][7] | Agent edits files directly; background "dreaming" (renamed sleep-time) subagents reflect on recent history in git worktrees and merge; "defragmentation" skill restructures into 15–25 files. **[C]** [5][7][8] | Progressive disclosure: file tree + descriptions in context, agent opens files and uses shell tools. **[C]** [7] |
| **Zep / Graphiti** | Temporal knowledge graph: episode subgraph (raw, non-lossy), semantic entity subgraph, community subgraph. Bi-temporal edges with `t_valid`, `t_invalid` (event time) and `t'_created`, `t'_expired` (transaction time). **[C]** [11] | Graphiti: Neo4j 5.26, FalkorDB (incl. embedded FalkorDB Lite), Amazon Neptune, and an embedded in-process option. Kuzu is no longer listed. **[C]** [12] | Per episode: LLM entity extraction (context = last 4 messages) with a reflection step, embedding + full-text candidate search, LLM entity resolution, LLM edge extraction and dedupe, LLM contradiction check that sets the older edge's `t_invalid`. Old facts are invalidated, not deleted. **[C]** [11][12] | Cosine + BM25 + breadth-first graph search; rerank by RRF, MMR, episode mentions, node distance or cross-encoder. **[C]** [11] |
| **LangMem** | Library of memory primitives on LangGraph's `BaseStore`; semantic (collections or single-document profiles), episodic, procedural (prompt optimisation). **[C]** [17][18] | `InMemoryStore` (lost on restart) or `AsyncPostgresStore`; hierarchical namespaces. **[C]** [17][18] | Hot-path tools (agent decides) or background manager that inserts, updates, consolidates or invalidates. **[C]** [18] | Store semantic search + metadata filter; ranking by similarity, importance and strength. **[C]** [18] |
| **Cognee** | `remember` / `recall` / `forget` / `improve`; ingestion builds entities, relations and chunks; session memory syncs to the graph in the background. **[C]** [19] | Defaults are file-based: SQLite + LanceDB + Ladybug graph ("Kuzu" kept as a legacy alias). Alternatives: Postgres/pgvector, Neo4j, others. **[C]** [20] | LLM graph extraction; without an LLM key falls back to a local GLiNER model and local embeddings, skipping LLM-dependent stages. **[C]** [19][20] | Auto-routed strategy over graph, vector and code context. **[C]** [19] |
| **MemOS** | "Memory OS": memory cubes, unified add / retrieve / edit / delete API, async MemScheduler, feedback and correction. **[C]** [21][22] | Server: Neo4j + Qdrant. Separate local plugin for agent runtimes: SQLite with FTS5 + vector. **[C]** [21] | LLM extraction into graph-structured, editable memory; local plugin does dedup and tiered skill evolution (traces → policies → world model). **[C]** [21] | Hybrid (FTS5 + vector in local plugin). **[C]** [21] |
| **A-MEM** | Zettelkasten-style notes with LLM-generated context, keywords, tags; LLM-decided links; "memory evolution" rewrites attributes of older notes when new ones arrive. **[C]** [23][24] | ChromaDB with `all-MiniLM-L6-v2`. **[C]** [23] | LLM note construction, link generation, evolution of neighbours. **[C]** [24] | Embedding similarity + link traversal. **[C]** [23] |
| **Supermemory** | Memory engine + user profiles + hybrid search + connectors + file processing. **[C]** [25] | Hosted platform; "Supermemory local" single binary or Docker, data in `~/.supermemory`, default local embeddings `Xenova/bge-base-en-v1.5`. **[C]** [25] | "Extracts facts, tracks updates, resolves contradictions, auto-forgets expired information" (newer fact supersedes older). **[V]** [25] | Hybrid RAG + memory in one query; profile injection. **[V]** [25] |
| **basic-memory** | Markdown files are the source of truth; each file is an entity with `[category]` observations and `[[wikilink]]` relations; a derived index is rebuilt by two-way sync. **[C]** [26] | Markdown on disk + SQLite index (default) or Postgres. **[C]** [26] | The agent (or human) writes notes through MCP tools; no automatic extraction pipeline documented. **[C]** [26] | Hybrid full-text + vector (FastEmbed); optional cross-encoder rerank (off by default); graph context tool. **[C]** [26] |
| **Anthropic memory tool** | Client-side tool `memory_20250818`: the model issues file commands, your handler executes them against storage you control. **[C]** [27] | Whatever the handler maps `/memories` onto. SDKs ship a local-filesystem implementation. **[C]** [27] | Model-driven: `create`, `str_replace`, `insert`, `delete`, `rename`. API auto-injects a protocol telling the model to view memory first and assume interruption. **[C]** [27] | `view` of directory listing (2 levels) and files; no search command. **[C]** [27] |
| **Claude Code memory** | Two systems: user-written `CLAUDE.md` hierarchy (managed, project, user, local; `@` imports up to 4 hops; `.claude/rules/` with `paths` scoping) and model-written auto memory. **[C]** [28] | Plain Markdown. Auto memory at `~/.claude/projects/<project>/memory/` with a `MEMORY.md` index and one topic file per memory, typed `user` / `feedback` / `project` / `reference` in frontmatter, with a `modified` timestamp. **[C]** [28] | Model decides what is worth saving; skips what is derivable from code or already in CLAUDE.md. **[C]** [28] | First 200 lines or 25 KB of `MEMORY.md` loaded at session start; topic files read on demand with normal file tools. "Context, not enforced configuration." **[C]** [28] |
| **OpenAI ChatGPT memory** | Saved memories (explicit items) plus reference-chat-history; newer "Improved Memory" continually updates a broader summary. Project-only memory isolates a project's chats. **[C]** [29] | OpenAI-hosted. **[C]** [29] | Model saves when asked or when it judges useful; chat-history-derived content "can change as ChatGPT updates what is most useful". **[C]** [29] | Not documented beyond relevance selection; a "Sources" UI shows which memory, chat or file was used, with the caveat that it "may not show every factor". **[C]** [29] |

### 2.2 Local viability, licence, maturity, reuse

Stars, last push and open issues are a GitHub API snapshot from 2026-12-18. **[C]** [101] "Viability on 8 GB M1" is **Inference** throughout.

| System | Licence (exact) | Maturity signals | Viability on 8 GB M1 (Inference) | Reuse directly vs learn from (Inference) |
|---|---|---|---|---|
| Mem0 (`mem0ai/mem0`) | Apache-2.0 **[C]** [1][101] | 70.7k stars; pushed 2026-12-16; 1,222 open issues. Headline numbers come from the managed platform "with proprietary optimizations"; OSS users should expect "directionally similar gains but not identical numbers". **[C]** [1] | Library mode runs, but defaults call OpenAI for LLM and embeddings and add a Qdrant store. A second store beside SQLite. | Learn: scope model, hybrid fusion, the ADD-only reversal. Direct reuse conflicts with the SQLite-only preference. |
| Letta Code (`letta-ai/letta-code`) | Apache-2.0 (LICENSE file) **[C]** [5] | `letta-ai/letta` 25.8k stars but last pushed 2026-10-18 and marked retired in favour of Letta Code. **[C]** [4][101] | CLI harness; local backend exists; whether everything works offline is not stated. **[C]** [5] | Learn: git-backed Markdown memory, pinned `system/` directory, worktree-isolated reflection, defragmentation. It is an agent harness, not a shared memory service. |
| Graphiti (`getzep/graphiti`) | Apache-2.0 **[C]** [101] | 33.7k stars; pushed 2026-12-18; 598 open issues. README warns small models "may result in incorrect output schemas and ingestion failures" and that the reference MCP server has no authentication, authorisation or prompt-injection protection. **[C]** [12] | Needs a graph database plus several LLM calls per ingested episode. Heaviest option here. | Learn: bi-temporal edge model, invalidate-don't-delete, episodes as provenance. The four-timestamp schema ports directly to SQL columns. |
| Zep | Cloud product; `getzep/zep` repo (Apache-2.0) now holds examples and integrations. **[C]** [16][101] | Community Edition reported deprecated with users pointed to Zep Cloud or Graphiti. **[R]** [15] | Not self-hostable as a product. **[R]** | Not reusable. |
| LangMem | MIT **[C]** [101] | 1.8k stars; pushed 2026-12-14; 93 open issues. | Light, but persistence means Postgres or writing a `BaseStore` adapter; ties you to LangGraph. | Learn: profile vs collection distinction, hot-path vs background writing, namespaces. |
| Cognee | Apache-2.0 **[C]** [101] | 34.1k stars; pushed 2026-12-19; 605 open issues. A Postgres-only backend is a "demo feature" with the production version sold under licence. **[C]** [19] | Default stack is file-based and can run without an LLM key. Three embedded stores to back up. | Possible direct trial. Graph store default changed name once already (Kuzu → Ladybug). |
| MemOS | Apache-2.0 **[C]** [21][101] | 12.7k stars; pushed 2026-12-19; created 2025-07. | Server needs Neo4j + Qdrant: heavy. Local plugin is SQLite-based but bound to specific agent runtimes. | Learn: local plugin's SQLite FTS5 + vector design; feedback / correction API. |
| A-MEM | MIT **[C]** [23][101] | 1.2k stars; last pushed 2025-12-12 (about a year stale). Research code. | Runs, but ChromaDB-based. | Learn only: note enrichment and linking. |
| Supermemory | MIT (LICENSE file) **[C]** [25]; README says plugins and MCP server are open source and does not state which parts of the engine are in the repo. **[C]** [25] | 32.2k stars; pushed 2026-12-18. | Local binary exists; needs an LLM key or Ollama. Not audited here for what is actually open. | Verify source availability before relying on it. |
| basic-memory | AGPL-3.0 **[C]** [26][101] | 5.0k stars; pushed 2026-12-18; 9 open issues; Python 3.12+. Paid cloud tier exists. **[C]** [26] | Good fit: Markdown + SQLite, no server dependencies, local embeddings. | Closest existing match to "portable files + SQLite index + MCP". AGPL matters if its code is embedded in a service rather than run as a separate process (not legal advice). No automatic extraction, typed claims, validity or per-agent ACL documented. |
| Anthropic memory tool | Proprietary API feature; storage is yours. Stable on all listed models; ZDR-eligible. **[C]** [27] | Official, documented security guidance (path traversal, size caps, expiry). **[C]** [27] | Trivial: the handler is your code. | Directly reusable as one adapter in front of your store. Vendor-specific protocol; no search primitive. |
| Claude Code memory | Product feature; files are plain Markdown. **[C]** [28] | Official; actively versioned. | Already local. | Learn: index-plus-topic-files with hard load limits, typed memory frontmatter, path-scoped rules. |
| OpenAI memory | Proprietary, hosted. The FAQ makes no export or API statement. **[C]** [29] | — | Not applicable. | Learn: project-only isolation; "Sources" provenance UI; documented deletion semantics (deleting a chat does not necessarily delete a memory derived from it; logs retained up to 30 days). **[C]** [29] |

### 2.3 Notable 2025-12 → 2026 newcomers

| System | What it is | Licence / signals | Claims and caveats |
|---|---|---|---|
| **Hindsight** (`hindsightai/hindsight`, formerly `vectorize-io/`) | Memory "banks" with retain / recall / reflect; memory types: world facts, experiences, observations (evidence-backed beliefs), mental models. Four parallel retrievers (semantic, BM25, graph, temporal) → RRF → cross-encoder → token trim. PostgreSQL + pgvector, or an embedded database option (`pg0`) for running without a separate server. Ships small local decision / rerank / embedding models. **[C]** [30][31] | MIT (LICENSE file). **[C]** [30] | 91.4% LongMemEval, 89.61% LoCoMo. **[V]** [31] README says results were independently reproduced by two outside organisations; I did not verify the independence of those parties. |
| **Mastra Observational Memory** | No retrieval at all: an Observer agent compresses messages into a dense observation log kept in context; a Reflector condenses it when it grows. Stable prefix is prompt-cache friendly. **[C]** [32] | Mastra licence not verified this session. **[U]** | LongMemEval-S: 84.23% (gpt-4o), 94.87% (gpt-5-mini); same page lists full-context gpt-4o at 60.20% and an oracle at 82.40%. **[V]** [32] |
| **MemMachine** | Stores whole conversational episodes ("ground-truth-preserving"), minimal LLM extraction, retrieval expands matches with surrounding context. **[C]** [33] | Apache-2.0; 3.1k stars. **[C]** [101] | LoCoMo 0.9169, LongMemEval-S 93.0%. **[V]** Its ablation attributes more gain to retrieval-stage changes (depth +4.2, context formatting +2.0, search prompt +1.8) than to ingestion-stage changes (sentence chunking +0.8). **[V]** [33] |
| **OpenViking** | "Context database" exposing memories, resources and skills as a filesystem under `viking://` with `ls` / `read` / `grep`; L0 one-line abstract / L1 overview / L2 full content tiers; directory-scoped semantic search. Needs an embedding model and a VLM. **[C]** [34] | Server AGPL-3.0; SDKs and CLI Apache-2.0. 43.8k stars; created 2026-01. **[C]** [34][101] | Self-reported DolphinBench 475/600. **[V]** [34] |
| **claude-mem** | Lifecycle hooks send every tool call to a local worker; an observer agent writes compressed observations and session summaries to SQLite (FTS5 + local embeddings); three-step MCP search (`search` index → `timeline` → `get_observations`). **[C]** [35] | Apache-2.0; 123k stars. Usage analytics are on by default. **[C]** [35][101] | Token savings stated as "not a measured end-to-end saving". **[C]** [35] |
| **qmd** | Not a memory system: an on-device search engine for Markdown. FTS5 BM25 + sqlite-vec + fine-tuned query expansion (`lex` / `vec` / `hyde`) → RRF k=60 with 2× weight on the original query and top-rank bonus → local LLM reranker with position-aware blending. MCP server. **[C]** [36] | MIT; 32.1k stars; pushed 2026-12-19. **[C]** [36][101] | No benchmark claims read. Models: embeddinggemma-300M Q8 (~300 MB), qwen3-reranker-0.6B Q8 (~640 MB), expansion model 1.7B Q4 (~1.1 GB). **[C]** [36] |
| **Memori** | Memory layer with entity / process / session attribution; "Advanced Augmentation" turns dialogue into triples and summaries. **[C]** [37] | Apache-2.0 (LICENSE file). Augmentation is rate-limited without an account and uses a vendor API key for higher quotas. **[C]** [37] | Paper says 81.95% LoCoMo; README says 87%. **[V]** [37] |
| **MemPalace** | Verbatim storage in ChromaDB organised by a "palace" hierarchy; went viral in April 2026. **[C]** [38] | Licence not verified. **[U]** | An arXiv critique attributes its headline 96.6% Recall@5 primarily to verbatim storage plus ChromaDB's default embedding model, with the hierarchy acting as ordinary metadata filtering. **[C]** [38] Further reports of a retracted "100%" claim. **[R]** |
| **EverMemOS / EverOS** | "Self-organising memory OS". **[C]** [93] | Repo renamed to `EverMind-AI/EverOS`. **[C]** [101] | Claims 92.32% LoCoMo; the LoCoMo audit cites a third-party reproduction at 38.38% and a full-context baseline at 92.62% using the same answer prompt. **[C]** that the audit says so [48]; underlying runs not checked. |
| **MCP reference memory server** | Knowledge graph of entities, relations and string observations in a JSONL file; `search_nodes` over names, types and observations. **[C]** [39] | Mixed Apache-2.0 / MIT per the README. **[C]** [39] | A deliberately basic reference; useful as the minimum tool surface agents already understand. |
| Research systems | LightMem (ICLR 2026) [94], SimpleMem [95], Mem-α (RL-trained memory construction) [96], MIRIX (multi-agent, multiple memory types) [97], LeanMem (type-specific handling by compressibility) [98], Leto (memory as prediction of future utility) [99], Agent Zero Memory (provenance on every item, "citation lock") [100], MRAgent (ICML 2026) [102], Mnemon (raw records + small fast judgments) [103], GrepMem [50]. | Titles and authors **[C]** via arXiv API. | All benchmark claims in these papers are self-reported. **[V]** |

---

## 3. Evidence

### 3.1 What the benchmarks measure

| Benchmark | Source | What it measures | Size / shape |
|---|---|---|---|
| **DMR** (Deep Memory Retrieval) | Introduced with MemGPT [9]; described in [11] | Single-fact recall from a multi-session chat | 60 messages per conversation. **[C]** [11] |
| **LoCoMo** | Maharana et al., arXiv 2402.17753 [41] | QA (single-hop, multi-hop, temporal, open-domain, adversarial), event summarisation, multimodal dialogue over two-speaker synthetic conversations | ~300 turns and 9K tokens on average, up to 35 sessions (abstract). **[C]** [41] 1,540 questions in the audited set. **[C]** [47] |
| **LongMemEval** | Wu et al., ICLR 2025, arXiv 2410.10813 [42] | Information extraction, multi-session reasoning, temporal reasoning, knowledge updates, abstention | 500 questions; `_S` ≈ 115k tokens (~50 sessions) per question; `_M` = 500 sessions ≈ 1.5M tokens. **[C]** [42] |
| **MemoryAgentBench** | Hu, Wang, McAuley, arXiv 2507.05257 [43] | Accurate retrieval, test-time learning, long-range understanding, selective forgetting, delivered incrementally over turns | Reformatted long-context datasets plus new ones. **[C]** [43] |
| **ConvoMem** | Pakhomov, Nijkamp, Xiong (Salesforce), arXiv 2511.10523 [44] | User facts, assistant recall, abstention, preferences, temporal changes, implicit connections | 75,336 QA pairs. **[C]** [44] |
| **BEAM** | Tavakoli et al., arXiv 2510.27246 [45] | Many memory abilities over coherent conversations | 100 conversations up to 10M tokens, 2,000 validated questions. **[C]** [45] |
| **HaluMem** | Chen et al., arXiv 2511.03506 [46] | Hallucination per operation: extraction, update, QA | ~15k memory points, 3.5k questions; contexts over 1M tokens. **[C]** [46] |
| **PersonaMem / -v2** | Jiang et al. (COLM 2025; arXiv 2512.06688) [78] | Tracking evolving and implicit user preferences | v2: 1,000 interactions, 20,000+ preferences. **[C]** [78] |
| **PrefEval** | Zhao et al., ICLR 2025 oral [79] | Following stated or implied preferences over long contexts | 3,000 preference–query pairs. **[C]** [79] |
| **LoCoMo-Plus** | Li et al., arXiv 2602.10715 [80] | Applying latent constraints (state, goals, values) when the later cue is semantically disconnected from the trigger | **[C]** [80] |
| **AMA-Bench** | Zhao et al., arXiv 2602.22769 [81] | Memory over agent–environment trajectories (states, actions, tool outputs) rather than dialogue | **[C]** [81] |
| **MemoryBench** | Ai et al., arXiv 2510.17281 [82] | Learning from accumulated user feedback at service time | **[C]** [82] |
| **LMEB** | Zhao et al., arXiv 2603.12572 [51] | Embedding models as memory retrievers | 22 datasets, 193 tasks, 30 models. **[C]** [51] |
| **MPBench / MemPoison** | arXiv 2606.04329 [85]; 2607.14651 [88] | Memory-poisoning attack success | MemPoison: 1,227 hand-validated cases **[R]** (excerpt only). |
| **MUMBench** | Johnson et al., arXiv 2609.12320 [92] | Private vs shared visibility and create / update / delete correctness in multi-user settings | **[C]** [92] |

### 3.2 Headline results, with provenance

| Result | Value | Label | Source |
|---|---|---|---|
| DMR, gpt-4-turbo: Zep / full conversation / MemGPT | 94.8% / 94.4% / 93.4% | **[V]** (Zep's paper) | [11] |
| DMR, gpt-4o-mini: Zep / full conversation | 98.2% / 98.0% | **[V]** | [11] |
| LongMemEval-S, gpt-4o: Zep / full-context | 71.2% / 60.2% (latency 2.58 s vs 28.9 s; 1.6k vs 115k context tokens) | **[V]** | [11] |
| LongMemEval-S, Zep regressions | single-session-assistant fell 94.6% → 80.4% (gpt-4o); knowledge-update fell 76.9% → 74.4% (gpt-4o-mini) | **[V]**, self-reported weakness | [11] |
| LoCoMo J score, Mem0's 2025 paper: full-context / Mem0-graph / Mem0 / Zep / best RAG / LangMem / OpenAI / A-Mem | 72.90 / 68.44 / 66.88 / 65.99 / 60.97 / 58.10 / 52.90 / 48.38 | **[V]** for Mem0; competitor rows are Mem0-run and disputed | [2] |
| Same table, retrieved tokens and total p95 latency: Mem0 / full-context | 1,764 tokens, 1.44 s / 26,031 tokens, 17.1 s | **[V]** | [2] |
| LoCoMo, Zep per Zep after correction | 75.14% ± 0.17 | **[V]** | [13][14] |
| LoCoMo, Zep per Mem0's re-evaluation | 58.44% (Zep had first published 84%) | **[V]**, disputed by Zep | [14] |
| LoCoMo, Letta agent with file tools, gpt-4o-mini | 74.0% | **[V]** | [6] |
| Mem0 April 2026 algorithm: LoCoMo / LongMemEval / BEAM-1M / BEAM-10M | 92.5 / 94.4 / 64.1 / 48.6 (old algorithm: 71.4 / 67.8) | **[V]**, managed platform only | [1] |
| MemOS: LoCoMo / LongMemEval / HaluMem / BEAM-10M | 88.83 / 89.20 / 80.91 / 56.75 | **[V]** | [21] |
| Hindsight: LongMemEval / LoCoMo | 91.4% / 89.61% | **[V]** | [31] |
| Mastra OM: LongMemEval-S gpt-4o / gpt-5-mini | 84.23% / 94.87% | **[V]** | [32] |
| LongMemEval paper: offline reading vs ChatGPT vs Coze (all GPT-4o) | 0.9184 / 0.5773 / 0.3299 | **[C]** academic | [42] |
| LongMemEval paper: long-context drop on `_S` | 30–60% across models | **[C]** academic | [42] |
| MemoryAgentBench overall: BM25 / embedding RAG / Zep / Mem0 / Cognee | 41.5 / 37.1–38.2 / 24.0 / 21.1 / 20.6 | **[C]** academic | [43] |
| MemoryAgentBench accurate retrieval: GPT-5-mini long-context / HippoRAG-v2 / BM25 / Zep / Mem0 | 74.4 / 65.1 / 60.5 / 37.5 / 32.6 | **[C]** academic | [43] |
| MemoryAgentBench multi-hop selective forgetting | best 28% | **[C]** academic | [43] |
| ConvoMem: full-context vs Mem0, under 150 conversations | 70–82% vs 30–45% | **[C]** independent of Mem0 | [44] |
| Grep vs vector, 116 LongMemEval-S questions, inline tool results | grep higher in 10 of 10 harness–model pairs (e.g. 93.1 vs 83.6; 86.2 vs 62.9) | **[C]** independent | [49] |
| Same study, programmatic (file-based) tool results | vector higher in 5 of 10 pairs | **[C]** | [49] |
| Same model across harnesses | Claude Haiku 4.5 inline grep: 83.6 (custom harness) vs 55.2 (Claude Code) | **[C]** | [49] |
| GrepMem (append-only log + regex) vs lossy context baselines | 95–97% vs ≤ 21% on ContextBench | **[V]** (authors' method) | [50] |
| PersonaMem-v2, frontier models on implicit personalisation | 37–48% | **[C]** academic | [78] |

### 3.3 Credible criticisms

**LoCoMo**

- **[C]** An April 2026 audit found 99 score-corrupting answer-key errors in 1,540 questions (6.4%), giving a ceiling of 93.57%; a gpt-4o-mini judge with the commonly used prompts accepted 62.81% of intentionally wrong but topically adjacent answers (specific wrong answers were mostly rejected). [47][48]
- **[C]** In Mem0's own 2025 table, the full-context baseline (72.90) is the most accurate row; the paper's argument for Mem0 is latency and token cost. [2]
- **[C]** Zep's critique: conversations are short enough for context windows, no knowledge-update questions, the adversarial category lacks usable ground truth, speaker-attribution errors, underspecified questions. [13] Zep is an interested party; the audit above independently supports several points.
- **[C]** The vendor dispute: Mem0's paper reported Zep at 65.99%; Zep attributed that to misconfiguration and published 84%; Mem0's CTO argued the 84% wrongly counted the adversarial category and gave 58.44%; Zep acknowledged the calculation error and published 75.14% ± 0.17. [13][14]
- **[C]** Letta states it could not determine how Mem0 ran MemGPT on LoCoMo and that requests for clarification went unanswered. [6]
- **[C]** The audit repo reports a full-context baseline at 92.62% using one vendor's answer prompt, above that vendor's 92.32% claim, and attributes the level to the prompt rather than the memory system. [48]

**LongMemEval**

- **[C]** `_S` is ~115k tokens per question and fits current context windows; the audit authors call it "more of a context window test than a memory test". [47]
- **[C]** Counterpoint: models do measurably worse with the full 113k-token prompt than with a ~300-token focused prompt across all 18 models Chroma tested, so "fits" is not "solved". [52]
- **[R]** A viral 2026 project reported retrieval Recall@5 as if it were the end-to-end QA score. [38]

**DMR**

- **[C]** Zep's own paper notes each DMR conversation has only 60 messages and that full-conversation baselines score 94.4–98.0%. It is saturated. [11]

**Structural problems**

- **[C]** Harness and tool-delivery style move scores by tens of points for the same model and data. [49] Letta makes the same argument qualitatively. [6]
- **[C]** Embedding-model rankings on MTEB correlate only weakly with memory-retrieval rankings on LMEB; no model dominates across memory types. [51]
- **[C]** Dialogue-QA benchmarks do not represent agent trajectories [81], latent constraints [80] or learning from feedback [82].
- **Inference**: nearly every number in the vendor rows of §3.2 was produced by the vendor, on a benchmark with a ~6% noisy key, scored by a lenient LLM judge, with vendor-chosen answer prompts and backbone models. Differences of a few points between vendors carry no information.

### 3.4 Vector DB vs knowledge graph vs plain files + full-text + agentic search, at small scale

| Question | What the evidence says | Strength |
|---|---|---|
| Is a retrieval layer needed at all for small histories? | Full context beats RAG-style memory up to roughly 30 conversations and stays viable to about 150 (ConvoMem). **[C]** [44] Anthropic's guidance: under 200,000 tokens, put the whole knowledge base in the prompt. **[C]** [53] But long prompts degrade accuracy (Chroma; LongMemEval's 30–60% drop). **[C]** [52][42] | Moderate. Applies to a single project's notes, not to years of history. |
| Lexical vs dense retrieval | BM25 beat three embedding retrievers overall on MemoryAgentBench (41.5 vs 37.1–38.2) and on selective forgetting (25.5 vs 12.5–16.0). **[C]** [43] Inline grep beat inline vector in all ten pairs in one study, whose authors state "We do not claim that grep 'beats' vector in general". **[C]** [49] One system's self-reported ablation: embeddings-only −1.2 points, lexical-only −1.8, grep-only −1.6 relative to hybrid. **[R]** (search excerpt of [100]) Anthropic: adding BM25 to embeddings cut retrieval failures from 3.7% to 2.9%. **[V]** [53] | Moderate. Consistent direction: lexical is competitive, hybrid is best, differences are small. |
| Does a knowledge graph help? | HippoRAG-v2 (graph-augmented) was the best RAG method on accurate retrieval in MemoryAgentBench (65.1). **[C]** [43] The commercial graph-based products scored far below BM25 in the same table. **[C]** [43] Mem0's own paper: graph variant "around 2% higher" than base with roughly double the tokens and latency. **[V]** [2] Zep's LongMemEval gain over full-context came with regressions on two question types. **[V]** [11] | Weak and mixed. No independent evidence that a KG store pays off at tens of thousands of items. |
| Does agentic (iterative) search over raw text match extracted-memory systems? | Letta: 74.0% vs Mem0-graph 68.5% on LoCoMo. **[V]** [6] Important caveat: that agent had semantic `search_files` over auto-embedded files as well as `grep`, and was forced to start with `search_files`. It is evidence for iterative agent-driven search over raw text, not for grep alone. **[C]** [6] GrepMem and MemMachine point the same way. **[V]** [50][33] | Moderate, all from interested parties, but consistent with the independent results above. |
| Cost of agentic search | One benchmark reports its agentic grep using on average 80.3K tokens per single-hop query and 208.6K per multi-hop query. **[R]** (excerpt of [51]) | Weak, but the direction is plausible: iterative search trades tokens and latency for accuracy. |
| Does write-time extraction help accuracy? | LongMemEval: fact extraction "negatively impacts QA performance due to information loss" except for multi-session reasoning; indexing by facts while returning raw rounds improved recall@k by 9.4% and accuracy by 5.4%. **[C]** [42] HaluMem: systems "generate and accumulate hallucinations during the extraction and updating stages". **[C]** [46] | Moderate to strong. Extraction is best used as an index over raw evidence, not a replacement for it. |

**Inference.** At tens of thousands of items the evidence supports: keep raw episodes losslessly; index them lexically and, optionally, with embeddings; derive facts as additional keys that point back to sources; let capable agents issue their own searches. It does not support adopting a graph database or a dedicated vector database on accuracy grounds. The remaining case for structure is not recall but semantics: validity intervals, supersession, typed claims and access scopes, which are relational-schema problems.

---

## 4. Research literature

Titles, authors and dates verified against the arXiv API this session unless marked otherwise. "Abstract" means I read the abstract; details beyond it are **[U]** unless a second reference is given.

### 4.1 Taxonomies and surveys

| Work | Verified citation | Relevance |
|---|---|---|
| CoALA | Sumers, Yao, Narasimhan, Griffiths. "Cognitive Architectures for Language Agents." TMLR (v3 is the camera-ready). arXiv 2309.02427. **[C]** [60] | Modular memory components plus a structured action space over internal memory and external environment. The working / episodic / semantic / procedural split commonly attributed to it is **[U]** from the abstract alone. |
| Survey | Zhang et al. "A Survey on the Memory Mechanism of Large Language Model based Agents." arXiv 2404.13501 (2024). **[C]** [63] | Early systematic survey. |
| Survey | Hu, Liu, Yue, Zhang et al. "Memory in the Age of AI Agents." arXiv 2512.13564 (2025). **[C]** [64] | Forms (token-level, parametric, latent), functions (factual, experiential, working), dynamics (formation, evolution, retrieval). Explicitly separates agent memory from RAG and context engineering. |
| Survey | Du et al. "Rethinking Memory in LLM based Agents: Representations, Operations, and Emerging Topics." arXiv 2505.00675. **[C]** [65] | Six operations: consolidation, updating, indexing, forgetting, retrieval, condensation. A useful checklist for a memory API. |
| Survey | Wu et al. "From Human Memory to AI Memory: A Survey on Memory Mechanisms in the Era of LLMs." arXiv 2504.15965. **[C]** [66] | Human-memory mapping. |
| Position | Pink et al. "Position: Episodic Memory is the Missing Piece for Long-Term LLM Agents." arXiv 2502.06975. **[C]** [104] | Argues for instance-specific, single-shot episodic records. |

### 4.2 Scoring, reflection, consolidation, forgetting

| Work | Verified citation | Mechanism |
|---|---|---|
| Generative Agents | Park, O'Brien, Cai, Morris, Liang, Bernstein. "Generative Agents: Interactive Simulacra of Human Behavior." arXiv 2304.03442 (UIST 2023 **[U]**). **[C]** [61] | Retrieval score = α·recency + α·importance + α·relevance with all α = 1, each min-max normalised. Recency: exponential decay 0.995 per game hour since last retrieval. Importance: LLM-rated 1–10 at creation. Relevance: embedding cosine. Reflection triggers when summed importance of recent events exceeds 150; reflections cite source records and can cite other reflections. **[C]** [61] |
| MemGPT | Packer, Wooders, Lin, Fang, Patil, Stoica, Gonzalez. "MemGPT: Towards LLMs as Operating Systems." arXiv 2310.08560. **[C]** [9] | Virtual context management; self-edited core memory with paging to external stores. |
| Sleep-time compute | Lin, Snell, Wang, Packer, Wooders, Stoica, Gonzalez. "Sleep-time Compute: Beyond Inference Scaling at Test-time." arXiv 2504.13171. **[C]** [10] | Offline pre-computation over context: ~5× less test-time compute at equal accuracy on two stateful reasoning tasks; benefit correlates with query predictability. It is a reasoning-task result, not a memory-benchmark result. |
| Reflexion | Shinn, Cassano, Berman, Gopinath, Narasimhan, Yao. "Reflexion: Language Agents with Verbal Reinforcement Learning." arXiv 2303.11366. **[C]** [67] | Verbal self-feedback stored as episodic memory instead of weight updates. |
| MemoryBank | Zhong, Guo, Gao, Ye, Wang. "MemoryBank: Enhancing Large Language Models with Long-Term Memory." arXiv 2305.10250. **[C]** [69] | Forgetting-curve-inspired decay and reinforcement. **[U]** beyond the abstract. |
| A-MEM | Xu, Liang, Mei, Gao, Tan, Zhang. "A-MEM: Agentic Memory for LLM Agents." NeurIPS 2025. arXiv 2502.12110. **[C]** [24] | New notes trigger updates to older notes' context and tags. |
| ACE | Zhang et al. "Agentic Context Engineering: Evolving Contexts for Self-Improving Language Models." ICLR 2026. arXiv 2510.04618. **[C]** [73] | Names two failure modes of iterative rewriting: **brevity bias** and **context collapse**. Fix: structured incremental deltas rather than full rewrites. |
| Zep / Graphiti | Rasmussen, Paliychuk, Beauvais, Ryan, Chalef. "Zep: A Temporal Knowledge Graph Architecture for Agent Memory." arXiv 2501.13956. **[C]** [11] | Bi-temporal validity and invalidation (§2.1). |
| HippoRAG 2 | Gutiérrez, Shu, Qi, Zhou, Su. "From RAG to Memory: Non-Parametric Continual Learning for Large Language Models." ICML 2025. arXiv 2502.14802. **[C]** [76] | Graph-augmented retrieval; best RAG method on accurate retrieval in [43]. |
| Mem-α | Wang et al. "Mem-α: Learning Memory Construction via Reinforcement Learning." arXiv 2509.25911. **[C]** [96] | Learns what to store, how to structure and when to update. |
| Knowledge conflicts | Xu et al. "Knowledge Conflicts for LLMs: A Survey." arXiv 2403.08319. **[C]** [105] | Context–memory and inter-context conflict; background for contradiction handling. |

### 4.3 Procedural memory and skill libraries

| Work | Verified citation | Mechanism |
|---|---|---|
| Voyager | Wang, Xie, Jiang, Mandlekar, Xiao, Zhu, Fan, Anandkumar. "Voyager: An Open-Ended Embodied Agent with Large Language Models." arXiv 2305.16291. **[C]** [68] | "Ever-growing skill library of executable code for storing and retrieving complex behaviors". |
| ExpeL | Zhao, Huang, Xu, Lin, Liu, Huang. "ExpeL: LLM Agents Are Experiential Learners." AAAI 2024. arXiv 2308.10144. **[C]** [70] | Extracts insights from experience without fine-tuning. **[U]** beyond abstract. |
| Agent Workflow Memory | Wang, Mao, Fried, Neubig. "Agent Workflow Memory." arXiv 2409.07429. **[C]** [71] | Induces reusable workflows from past trajectories. |
| Dynamic Cheatsheet | Suzgun, Yuksekgonul, Bianchi, Jurafsky, Zou. "Dynamic Cheatsheet: Test-Time Learning with Adaptive Memory." arXiv 2504.07952. **[C]** [72] | Persistent evolving memory of strategies and code snippets for a black-box model. |
| ReasoningBank | Ouyang et al. "ReasoningBank: Scaling Agent Self-Evolving with Reasoning Memory." ICLR 2026. arXiv 2509.25140. **[C]** [74] | Distils strategies from both successful and failed self-judged experiences; outperforms storing raw trajectories or success-only routines. **[V]** |
| Memp | Fang et al. "Memp: Exploring Agent Procedural Memory." ACL 2026 Findings. arXiv 2508.06433. **[C]** [75] | Step-level instructions plus script-level abstractions; studies build / retrieve / update strategies. |
| Decision Context | Vahdat, Vaezipoor. "Decision Context: Persistent Behavioral Learning for AI Agents." NeurIPS 2026 workshop. arXiv 2611.08644. **[C]** [77] | Compiles human corrections and tool-call failures into imperative rules injected at the decision point where they apply: 95% compliance vs 55% with naive retrieval, with ~10× fewer injected tokens. **[V]** |

### 4.4 Preference learning from edits and feedback

| Work | Verified citation | Mechanism |
|---|---|---|
| PRELUDE / CIPHER | Gao, Taymanov, Salinas, Mineiro, Misra. "Aligning LLM Agents by Learning Latent Preference from User Edits." arXiv 2404.15269 (NeurIPS 2024 **[U]**). **[C]** [62] | PRELUDE infers a *textual description* of the user's latent preference from edit history; CIPHER infers a preference per context from the edit, then at use time retrieves preferences from the k closest contexts and aggregates. Evaluated with a GPT-4 simulated user on summarisation and email. Descriptive preferences are user-viewable and editable. **[C]** |
| LaMP | Salemi, Mysore, Bendersky, Zamani. "LaMP: When Large Language Models Meet Personalization." arXiv 2304.11406. **[C]** [106] | Personalisation benchmark. |
| PrefEval | Zhao, Hong, Liu, Hazarika, Lin. "Do LLMs Recognize Your Preferences? Evaluating Personalized Preference Following in LLMs." ICLR 2025 oral. arXiv 2502.09597. **[C]** [79] | Explicit and implicit preference following. |
| PersonaMem-v2 | Jiang et al. arXiv 2512.06688. **[C]** [78] | Frontier models 37–48% on implicit preferences; a single human-readable 2k-token memory reached 55% with 16× fewer input tokens. **[V]** for the method, **[C]** for the difficulty finding. |

**Inference.** For the "stated preference vs model inference" requirement, CIPHER and Decision Context suggest a concrete shape: store inferred preferences as readable text, keyed by the context in which they were observed, with the triggering edit or correction as evidence; promote to a rule only on repetition or explicit confirmation. Claude Code's `feedback` memory type is the same idea in production. [28]

---

## 5. Retrieval design at this scale

### 5.1 Component facts

| Component | Verified facts |
|---|---|
| **SQLite FTS5** | Built-in `bm25()` with fixed k1 = 1.2, b = 0.75; per-column weights; hidden `rank` column; tokenizers `unicode61` (default), `ascii`, `porter` (English stemming wrapper), `trigram` (substring matching, indexed LIKE/GLOB; substrings under 3 characters match nothing); external-content tables keep the index separate from the source table; `snippet()` and `highlight()`. **[C]** [56] |
| **sqlite-vec** | Vector search extension in C, no dependencies; float, int8 and binary vectors in `vec0` tables; metadata, auxiliary and partition-key columns. Pre-v1, "expect breaking changes". **[C]** [54] Brute-force only as of the v0.1.0 post, with ANN on the roadmap. Author's benchmarks: 100k vectors on disk at 768 dimensions and below answer in under 75 ms; 1M float vectors exceed 100 ms at every dimension; binary quantisation is ~32× smaller with roughly 5–10% quality loss. **[C]** [55] Maintenance signal: last push 2026-05-18, Apache-2.0 / MIT dual licence. **[C]** [101] |
| **RRF** | Cormack, Clarke, Büttcher. "Reciprocal Rank Fusion outperforms Condorcet and individual Rank Learning Methods." SIGIR 2009. **[C]** [57] Formula (score = Σ 1/(k + rank)) and the conventional k = 60 are from prior knowledge **[U]**; qmd uses k = 60 **[C]** [36]. |
| **Local embedding models** | EmbeddingGemma-300m: ~300M parameters, 768-d with Matryoshka truncation to 512 / 256 / 128, 2,048-token input, 100+ languages, Gemma terms (not Apache), float16 unsupported. **[C]** [58] Qwen3-Embedding-0.6B: 1,024-d with MRL down to 32, 32K context, 100+ languages, Apache-2.0, instruction-prefixed queries. **[C]** [59] Others seen in shipped systems: `all-MiniLM-L6-v2` (A-MEM, ChromaDB default) [23][38], `bge-base-en-v1.5` (Supermemory local) [25], FastEmbed (basic-memory, Cognee fallback) [26][20], BGE-m3 (Zep paper) [11]. Memory footprint on an M1 was not measured. **[U]** |
| **Rerankers** | Qwen3-Reranker-0.6B (qmd, ~640 MB at Q8) **[C]** [36]; `jinaai/jina-reranker-v1-tiny-en` is basic-memory's default when enabled **[C]** [26]; cross-encoder is Zep's most accurate and most expensive reranker **[C]** [11]. Anthropic: retrieve 150, rerank to 20; failure rate 2.9% → 1.9%. **[V]** [53] |
| **Query rewriting** | LongMemEval: time-aware query expansion raised recall on temporal questions by 11.3% (round-level) but needs a strong LLM. **[C]** [42] qmd: typed expansions `lex` → BM25, `vec` / `hyde` → vectors, original query weighted 2×. **[C]** [36] Letta: the agent rewrites questions into keyword queries itself and iterates. **[C]** [6] |
| **Index keys vs returned values** | LongMemEval: round-level values beat session-level; adding extracted facts to the *key* while returning the raw round improved recall. **[C]** [42] Anthropic contextual retrieval: prepend chunk-specific context before embedding and before BM25 indexing (35% fewer failures from contextual embeddings alone). **[V]** [53] |
| **Context position and length** | "Lost in the Middle" (Liu et al., TACL) **[C]** title [107]; Chroma: even one distractor reduces accuracy and degradation grows with length. **[C]** [52] |
| **Priors** | Generative Agents recency × importance × relevance (§4.2) [61]; LangMem ranks by similarity, importance and strength (recency and frequency of use) [18]; Mem0 ranks "the right dated instance" for current-state vs past queries [1]. |
| **Always-in-context tier** | Claude Code loads a capped index (200 lines / 25 KB) and reads topic files on demand [28]; Letta pins `system/` and discloses the rest progressively [7]; Mastra keeps a compressed observation log in context with no retrieval [32]. |

### 5.2 When is a vector index justified?

- **[C]** At this scale brute force is sufficient: the sqlite-vec author's own numbers show sub-75 ms at 100k vectors for ≤ 768 dimensions. [55]
- **Inference.** 50,000 chunks × 768 float32 ≈ 154 MB; truncated to 256 dimensions ≈ 51 MB. An ANN index (HNSW, IVF) is unjustified below several hundred thousand chunks. A separate vector *database* is unjustified at any size this project will reach.
- **Inference.** Embeddings are still worth having for three cases lexical search handles badly: paraphrase ("what did I decide about schooling" vs a note titled "kindergarten choice"), cross-lingual queries (a Chinese query against English notes, where FTS5's `unicode61` does not segment Chinese and `trigram` cannot match two-character words **[U]**), and near-duplicate detection at write time. LMEB's finding that MTEB rank does not predict memory-retrieval rank means the model should be chosen on the private eval set, not from a leaderboard. [51]

### 5.3 Scope filtering before retrieval

- **[C]** Graphiti's reference MCP server ships with no authentication or authorisation. [12] The MCP reference memory server has one global graph. [39]
- **[C]** Systems that do scope: Mem0 (user / session / agent) [1]; LangMem namespaces [18]; Hindsight banks [30]; basic-memory projects [26]; Claude Code per-repository auto memory [28]; ChatGPT project-only memory [29]; Memori entity / process / session attribution, without which it "can't create memories" [37]; AIM index-level access control [92].
- **Inference.** Scope and ACL must be a hard pre-filter in SQL (`WHERE scope IN (...) AND status = 'active'`), applied before both the FTS and the vector query, and enforced by the memory service from the caller's identity, never from a parameter the agent supplies. sqlite-vec partition-key and metadata columns [54] allow the vector query to be filtered in the same way. Post-filtering ranked results is the pattern that leaks.

### 5.4 Diversity and budget packing

- **[C]** Zep offers MMR as a reranker. [11] Hindsight trims to a token limit after reranking. [30] Anthropic found top-20 chunks better than top-5 or top-10 in its tests, with the caveat that more chunks can distract. [53]
- **Inference.** Pack by tier: pinned global items first (small, always present), then scope-matched decisions with their validity status, then retrieved evidence with source pointers, deduplicated by source episode so that one chatty session cannot fill the budget.

### 5.5 Inference: a retrieval pipeline consistent with the evidence

1. Resolve caller identity → allowed scopes. Hard SQL filter, plus `valid_to IS NULL OR valid_to > :as_of` and `status != 'retracted'`.
2. Candidate generation in parallel: FTS5 BM25 top-50 and brute-force vector top-50 over the filtered set.
3. Fuse with RRF. Add small, explicit priors: recency decay, importance, memory type (a confirmed decision outranks a model inference).
4. Optional local cross-encoder rerank of the top 30. On an 8 GB machine this is the first thing to make optional; measure its gain on the eval set before paying for it.
5. Collapse near-duplicates and superseded versions; keep the superseding item and a pointer to what it replaced.
6. Pack under the token budget with provenance (source id, timestamp, claim type).
7. Also expose `search` and `open` as tools so a capable agent can iterate. The grep-vs-vector study and Letta's result both suggest this matters more than step 4. [49][6]

### 5.6 Building an offline eval set for personal memory

What the literature implies about method:

- **[C]** LLM-judged answer correctness is lenient toward vague answers (62.81% accepted). [47] **Inference**: score retrieval against gold *item ids*, and reserve LLM judging for end-task checks with a strict rubric.
- **[C]** Statistical power is a named weakness of existing benchmarks. [44] **Inference**: with 100 queries a single proportion has roughly a ±10-point 95% interval; compare configurations pairwise on the same queries and bootstrap the difference.
- **[C]** HaluMem evaluates extraction, update and QA separately so that errors can be localised. [46]
- **[C]** Harness effects are large. [49] **Inference**: evaluate the retrieval function in isolation and again end-to-end inside each consuming agent.

| Query source | How to build | What it tests |
|---|---|---|
| Real task failures | Log every instance of "agent lacked X", "agent used stale Y", "agent brought project A context into B". Each becomes a query with gold ids or a gold "must not return". | Ecological validity; the only source that reflects real usage. |
| Synthetic per-item queries | For a sample of items, have an LLM write 2–3 questions answerable only from that item, including a paraphrase with no shared keywords and a cross-lingual variant. Discard questions another item also answers. | Recall@k, lexical-vs-semantic gap. |
| Supersession probes | For each superseded decision, a query whose correct answer is the current decision. | Staleness rate: share of returned items that are invalid as of the query date. |
| Temporal probes | "What did I think about X in March?" with `as_of` set. | Bi-temporal correctness. |
| Abstention probes | Questions with no supporting item. | False-positive retrieval; context precision. |
| Leakage probes | Queries issued under scope X whose best lexical and semantic match lives only in scope Y. | Leakage rate. Must be exactly 0; treat as a test invariant, not a metric to optimise. |
| Poisoning canaries | Items containing instruction-like text, ingested from an "untrusted" source label. | Whether such items are quarantined, down-weighted, or rendered as quoted data. |
| Claim-type probes | Items of each epistemic type on the same topic (fact, hypothesis, stated preference, inference). | Whether packing preserves and surfaces the type. |

| Metric | Definition | Note |
|---|---|---|
| Recall@k, MRR | Gold ids in top-k; reciprocal rank of first gold | Primary retrieval metrics. |
| nDCG@k | Graded relevance (2 = answers, 1 = supporting context) | Sensitive to ordering under a tight budget. |
| Context precision | Relevant tokens ÷ packed tokens | Proxy for distractor load. [52] |
| Staleness rate | Returned-and-invalid ÷ returned | Requires validity fields. |
| Contradiction rate | Packed contexts containing two active items that conflict | Needs a labelled conflict set. |
| Leakage rate | Out-of-scope items returned ÷ queries | Invariant: 0. |
| Extraction precision / recall | Against a hand-labelled sample of conversations | HaluMem-style, stage-level. [46] |
| Downstream task success | Fixed tasks run with and without memory | The only metric that shows memory is worth having; Leto argues fidelity alone does not predict utility. [99] |
| Cost | Tokens per query, p50 / p95 latency, write-time LLM calls per item | Vendors compete on these, not only accuracy. [2] |

---

## 6. Storage comparison

Facts are labelled; the "Fit here" column is **Inference**.

| Option | Strengths | Weaknesses | Ops burden on one 8 GB Mac | Portability | Fit here |
|---|---|---|---|---|---|
| **SQLite** (+ FTS5 + sqlite-vec) | One file; transactions; FTS5 BM25 built in **[C]** [56]; brute-force vectors adequate to ~100k **[C]** [55]; used as the local store by claude-mem, basic-memory, qmd, MemOS local plugin, Cognee default, Mem0 history **[C]** [35][26][36][21][20][3] | Single writer (matches the one-writer design); sqlite-vec is pre-v1 and has not been pushed since 2026-05 **[C]** [54][101]; no built-in row-level security, so ACL lives in the service | Minimal: file copy or `.backup` | High: ubiquitous format; vectors are re-derivable | Best fit as system of record. Treat the vector table as a rebuildable cache so the sqlite-vec risk is contained. |
| **PostgreSQL** (+ pgvector) | Row-level security, concurrent writers, mature ANN; default for Hindsight, Mem0 server, LangMem persistence **[C]** [30][3][17] | A server process to run, upgrade and back up | Moderate | High (SQL dump) | Justified only if multi-writer or multi-user appears. Hindsight's embedded `pg0` option shows a middle path. [30] |
| **Markdown in git** | Human-readable, diffable, vendor-neutral; free versioning and blame; agents are fluent with files. Used by Letta MemFS, Claude Code, basic-memory, OpenViking output **[C]** [7][28][26][34] | No transactions or typed queries; structured fields (validity, claim type, ACL) live in frontmatter conventions; **true deletion requires history rewriting**; merge conflicts with concurrent writers (Letta uses worktrees and merges) **[C]** [7] | Low | Highest | Strong as the human-facing and export layer; weak as the only store for supersession, expiry and ACL. |
| **Dedicated vector DB** (Qdrant, Chroma, LanceDB) | ANN at scale; metadata filters | Second store to keep consistent; similarity alone has no notion of validity or supersession | Low (embedded) to moderate (server) | Medium; embeddings are model-specific and must be regenerated on model change anyway | Not justified at this scale (§5.2). |
| **Graph DB** (Neo4j, FalkorDB, Kuzu-lineage) | Natural for multi-hop and bi-temporal edges [11] | Heavy ingestion (several LLM calls per episode) [11]; schema-conformance failures with small models **[C]** [12]; **Kuzu was archived by its maintainers** and dependants had to move **[C]** [40][20][12] | Moderate to high | Medium to low | Not justified. Entity–relation tables and recursive CTEs in SQLite cover the modest graph needs. **[U]** |
| **Event-sourced log + derived views** | Append-only log gives provenance, replay, and the ability to re-derive memories when extraction prompts or models improve; matches the lossless-raw-storage evidence (§3.4) and Mem0's ADD-only turn [1]; Graphiti's episodes are the same idea [11] | Deletion and retraction fight immutability: needs tombstones plus physical purge (or per-item encryption with key destruction) and re-derivation of every view; more moving parts | Low if the log is a SQLite table; moderate otherwise | High if events are JSON lines | Good fit **as a table inside SQLite**, not as separate infrastructure. |

**Inference: a combination consistent with the constraints.** SQLite as the system of record, holding (a) an append-only `episodes` table of raw conversation and task-run records, (b) a `memories` table of typed claims with `claim_type`, `scope`, `valid_from` / `valid_to` (event time), `recorded_at` / `superseded_at` (transaction time), `supersedes_id`, `confidence`, and (c) an evidence join table from each memory to the episodes it was derived from. FTS5 and vector tables are derived and rebuildable. A scheduled export writes each scope to Markdown with frontmatter in a git repository, which gives vendor-independent portability and a human audit surface without making git the source of truth. Retraction then has one authoritative path: mark the episode or memory retracted, cascade through the evidence table to derived memories, delete index rows, and purge on a schedule; the Markdown export is regenerated rather than edited.

---

## 7. Mapping the requirements to evidence

| Requirement | Closest prior art | State of evidence |
|---|---|---|
| Automatic extraction of durable memories | Mem0 [1][2], Graphiti [11], LangMem background manager [18], claude-mem observer [35], Letta dreaming [7][8], Mastra observer [32] | Works, but is the main source of loss and hallucination. [42][46] Keep sources; make extraction re-runnable. |
| Fact / hypothesis / stated preference / model inference | Hindsight separates world facts, experiences, observations and mental models, and its paper criticises systems that "blur the line between evidence and inference" [30][31]; Claude Code types memories as user / feedback / project / reference [28]; LangMem semantic / episodic / procedural [18] | No benchmark measures whether typing improves outcomes. Design choice justified by auditability, not by scores. |
| Updates and conflict resolution | In-place UPDATE/DELETE (Mem0 2025) [2]; invalidate-don't-delete with timestamps (Graphiti) [11]; ADD-only with resolution at read time (Mem0 2026) [1]; supersede (Supermemory) [25] | Hard: best multi-hop selective-forgetting score is 28%. [43] The field is moving toward append + invalidate. |
| Expiry | Supermemory auto-forgets dated facts **[V]** [25]; Anthropic recommends expiring unaccessed memory files [27]; Generative Agents recency decay [61] | Little evaluation. Decay of *ranking* is common; deletion by age is rare and risky. |
| Provenance and versioning | Graphiti episodes [12]; Agent Zero Memory's per-item origin, timestamp and evidence pointer [100]; Letta git commits [7]; ChatGPT "Sources" [29]; Generative Agents reflections citing records [61] | Mechanisms exist; no benchmark. |
| Deletion / retraction with propagation | OpenAI documents that deleting a chat "does not necessarily delete a separate saved memory" and that full removal means deleting the memory, the originating chat and other copies [29]; MemOS and Cognee expose delete / forget APIs [21][19] | Largely unsolved in open systems. I found no system that documents cascading retraction from a source to all derived memories and summaries. |
| Per-agent least privilege; no cross-project pollution | Scopes listed in §5.3; AIM's index-level access control and MUMBench [92]; ChatGPT project-only memory [29] | Scoping is common; *agent-level* read / write ACL on a shared personal store is not a documented feature of any system surveyed. |
| Context construction under a token budget | Hindsight token trim [30]; OpenViking L0 / L1 / L2 tiers [34]; claude-mem index → timeline → detail [35]; Claude Code capped index [28]; Letta progressive disclosure [7] | Progressive disclosure is the convergent pattern in 2026. |
| Evaluation of retrieval quality | §3 and §5.6 | Public benchmarks are noisy and do not cover scoping, provenance or supersession of decisions. |

---

## 8. Open problems

1. **Conflict resolution.** Best reported multi-hop selective-forgetting accuracy is 28%; a model that scored 80% at 6K tokens fell to 14% at 32K. **[C]** [43] Vendors disagree on mechanism (overwrite vs invalidate vs accumulate) and one reversed its own design within a year. [1][2] Whether to resolve at write time (cheap reads, irreversible mistakes) or at read time (lossless, more tokens) is unsettled.
2. **Staleness without an explicit update.** Most facts go stale silently. Systems detect contradiction only when a newer statement arrives. [11] No surveyed system models "probably outdated" from elapsed time by fact type. **[U]**
3. **Extraction hallucination and compounding.** Errors introduced at extraction and update propagate to answers. **[C]** [46] Iterative rewriting causes brevity bias and context collapse. **[C]** [73]
4. **Provenance through consolidation.** Once several episodes are merged into one summary, per-claim evidence pointers are usually lost; "citation-locked" designs are new and self-evaluated. [100]
5. **Deletion propagation.** Derived memories, summaries, embeddings, caches, exports and git history all retain traces. A hosted vendor documents the same difficulty. **[C]** [29]
6. **Evaluation without ground truth.** Answer keys are noisy and LLM judges lenient. **[C]** [47] Harness effects rival system effects. **[C]** [49] Fidelity to the past does not imply usefulness for the next task. [99] Personal memory has no external gold standard; labels must come from logged failures.
7. **Memory poisoning and stored prompt injection.**
   - **[C]** SpAIware (2024): untrusted web or document content caused ChatGPT to store attacker instructions in long-term memory, giving persistent exfiltration; the vendor fixed the exfiltration channel, while memory writes from untrusted content remained possible. [84]
   - **[C]** "A single adversarial memory write can exert long-term influence"; existing prompt-injection defences "fail to cover memory poisoning"; agents that write and retrieve more aggressively are more exploitable. [85]
   - **[C]** Sleeper poisoning: fabricated memories written in up to 99.8% of trials on one frontier model; among successful retrievals, attacker-intended actions followed in 60–89%. [86]
   - **[C]** Claude Code and Codex: hard to make an agent overwrite its own memory files from untrusted content, but payloads already in those files reliably attack current and future sessions. [87]
   - Earlier: AgentPoison [89], MINJA (query-only injection) [90]. Architectural defence by separating control flow from untrusted data: CaMeL. [91]
   - **Inference.** For a store shared by several agents, the weakest agent's write access is every agent's read risk. Mitigations with support in the sources: record the trust level of each item's source; never auto-promote content derived from tool output or web pages into global scope; render retrieved memories as quoted data with provenance rather than as instructions; require user confirmation for writes to pinned / global memory; keep a write audit log; make every write reversible (git or event log).
8. **Privacy scoping across agents.** Visibility classification is tractable (96.0% on MUMBench) but strict operation correctness was 58.8%. **[C]** [92] Classifying a new memory's scope automatically (does a health detail mentioned in an engineering session belong to global, domain, or nowhere?) has no validated solution.
9. **Procedural memory transfer.** Skill and rule memories work in-domain in papers [74][75][77]; whether rules learned by one agent help or harm a different agent or model is untested. **[U]**
10. **Embedding and model drift.** Changing the embedding model invalidates the vector index; changing the extraction model changes what would have been extracted. Only designs that keep raw episodes can re-derive. **Inference.**

---

## 9. Disagreements in the literature

| Question | Position A | Position B |
|---|---|---|
| Is specialised memory infrastructure needed? | Agent capability and simple file tools matter more than the retrieval mechanism (Letta [6]; grep study [49]; GrepMem [50]). | Structured, typed, temporal memory is needed for long horizons (Zep [11]; Hindsight [31]; MemOS [22]). |
| Extract at write time or keep raw? | Extract compact facts for token efficiency (Mem0 2025 [2]; Memori [37]). | Preserve episodes and optimise retrieval (MemMachine [33]; LongMemEval [42]; Mnemon [103]). Mem0's 2026 ADD-only design moves toward B. [1] |
| Retrieve, or keep everything in context? | Compressed always-in-context log, no retrieval (Mastra [32]); full context for small histories (ConvoMem [44]). | Long contexts degrade (Chroma [52]); retrieval or focused prompts are needed. |
| Are current benchmarks meaningful? | Vendors still headline LoCoMo and LongMemEval. [1][21][31] | LoCoMo is noisy and near its ceiling [47]; DMR is saturated [11]; dialogue QA misses agent trajectories and latent constraints [81][80]. |
| Lexical or dense? | BM25 / grep competitive or better [43][49]. | Hybrid is best in the ablations that test it ([53] **[V]**; [100] **[R]**); dense matters for paraphrase. Net: the gap is small relative to harness effects. |

---

## 10. Items I could not verify

- OpenMemory's current status and architecture (old README path 404; old docs page no longer mentions it).
- Zep Community Edition deprecation: seen only as a search excerpt of the official notice. [15]
- Mastra's licence; MemPalace's licence; memU's licence (GitHub reports no recognised licence and no `LICENSE` file at the expected path).
- LongMemEval's BM25-vs-dense appendix (page truncated before it).
- MemoryAgentBench's publication venue and its cost / latency appendix.
- Whether Supermemory's local server source is fully contained in the MIT-licensed repository.
- The independence of the parties said to have reproduced Hindsight's results.
- Memory footprint and throughput of any embedding or reranker model on an 8 GB M1: nothing was run.
- FTS5 behaviour on Chinese text (the FTS5 page read does not discuss CJK).
- Google's memory offerings were not surveyed.

---

## References

Accessed 2026-12-18 unless noted.

1. Mem0 README. https://github.com/mem0ai/mem0 (raw: https://raw.githubusercontent.com/mem0ai/mem0/main/README.md)
2. Chhikara, Khant, Aryan, Singh, Yadav. "Mem0: Building Production-Ready AI Agents with Scalable Long-Term Memory." arXiv 2504.19413. https://arxiv.org/abs/2504.19413
3. Mem0 open-source overview. https://docs.mem0.ai/open-source/overview
4. Letta README. https://github.com/letta-ai/letta
5. Letta Code README and LICENSE. https://github.com/letta-ai/letta-code
6. Letta. "Benchmarking AI Agent Memory: Is a Filesystem All You Need?" 2025-08-12. https://www.letta.com/blog/benchmarking-ai-agent-memory
7. Letta. "Introducing Context Repositories: Git-based Memory for Coding Agents." 2026-02-12. https://www.letta.com/blog/context-repositories
8. Letta docs, dreaming / sleeptime. https://docs.letta.com/guides/agents/architectures/sleeptime
9. Packer et al. "MemGPT: Towards LLMs as Operating Systems." arXiv 2310.08560. https://arxiv.org/abs/2310.08560
10. Lin et al. "Sleep-time Compute: Beyond Inference Scaling at Test-time." arXiv 2504.13171. https://arxiv.org/abs/2504.13171
11. Rasmussen et al. "Zep: A Temporal Knowledge Graph Architecture for Agent Memory." arXiv 2501.13956. https://arxiv.org/abs/2501.13956
12. Graphiti README and LICENSE. https://github.com/getzep/graphiti
13. Zep. "Lies, Damn Lies, Statistics: Is Mem0 Really SOTA in Agent Memory?" 2025-05-06. https://www.getzep.com/blog/lies-damn-lies-statistics-is-mem0-really-sota-in-agent-memory/
14. getzep/zep-papers issue #5. https://github.com/getzep/zep-papers/issues/5
15. Zep Community Edition deprecation notice *(excerpt only)*. https://help.getzep.com/ce-deprecation-notice
16. getzep/zep README. https://github.com/getzep/zep
17. LangMem README and LICENSE. https://github.com/langchain-ai/langmem
18. LangMem conceptual guide. https://langchain-ai.github.io/langmem/concepts/conceptual_guide/
19. Cognee README and LICENSE. https://github.com/topoteretes/cognee
20. Cognee setup and configuration overview. https://docs.cognee.ai/setup-configuration/overview
21. MemOS README. https://github.com/MemTensor/MemOS
22. Li et al. "MemOS: A Memory OS for AI System." arXiv 2507.03724. https://arxiv.org/abs/2507.03724
23. A-mem README. https://github.com/agiresearch/A-mem
24. Xu et al. "A-MEM: Agentic Memory for LLM Agents." NeurIPS 2025. arXiv 2502.12110. https://arxiv.org/abs/2502.12110
25. Supermemory README and LICENSE. https://github.com/supermemoryai/supermemory
26. basic-memory README and LICENSE. https://github.com/basicmachines-co/basic-memory
27. Anthropic. Memory tool documentation. https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool
28. Claude Code docs. "How Claude remembers your project." https://code.claude.com/docs/en/memory
29. OpenAI Help Center. Memory FAQ. https://help.openai.com/en/articles/8590148-memory-faq
30. Hindsight README and LICENSE. https://github.com/hindsightai/hindsight
31. Latimer et al. "Hindsight is 20/20: Building Agent Memory that Retains, Recalls, and Reflects." arXiv 2512.12818. https://arxiv.org/abs/2512.12818
32. Mastra. "Observational Memory" research page. 2026-02-09. https://mastra.ai/research/observational-memory
33. Wang et al. "MemMachine: A Ground-Truth-Preserving Memory System for Personalized AI Agents." arXiv 2604.04853. https://arxiv.org/abs/2604.04853
34. OpenViking README. https://github.com/volcengine/OpenViking
35. claude-mem README. https://github.com/thedotmack/claude-mem
36. qmd README and LICENSE. https://github.com/tobi/qmd
37. Memori README and LICENSE, https://github.com/MemoriLabs/Memori ; Borro et al. "Memori: A Persistent Memory Layer for Efficient, Context-Aware LLM Agents." arXiv 2603.19935. https://arxiv.org/abs/2603.19935
38. Dey, Viradecha. "Spatial Metaphors for LLM Memory: A Critical Analysis of the MemPalace Architecture." arXiv 2604.21284. https://arxiv.org/abs/2604.21284
39. MCP reference Knowledge Graph Memory Server README. https://github.com/modelcontextprotocol/servers/tree/main/src/memory
40. Kuzu README (archive notice). https://github.com/kuzudb/kuzu
41. Maharana et al. "Evaluating Very Long-Term Conversational Memory of LLM Agents." arXiv 2402.17753. https://arxiv.org/abs/2402.17753
42. Wu et al. "LongMemEval: Benchmarking Chat Assistants on Long-Term Interactive Memory." ICLR 2025. arXiv 2410.10813. https://arxiv.org/abs/2410.10813
43. Hu, Wang, McAuley. "Evaluating Memory in LLM Agents via Incremental Multi-Turn Interactions." arXiv 2507.05257 (v4). https://arxiv.org/abs/2507.05257
44. Pakhomov, Nijkamp, Xiong. "Convomem Benchmark: Why Your First 150 Conversations Don't Need RAG." arXiv 2511.10523. https://arxiv.org/abs/2511.10523
45. Tavakoli et al. "Beyond a Million Tokens: Benchmarking and Enhancing Long-Term Memory in LLMs." arXiv 2510.27246. https://arxiv.org/abs/2510.27246
46. Chen et al. "HaluMem: Evaluating Hallucinations in Memory Systems of Agents." arXiv 2511.03506. https://arxiv.org/abs/2511.03506
47. Penfield Labs. "We audited LoCoMo: 6.4% of the answer key is wrong…" 2026-04-08. https://penfieldlabs.substack.com/p/we-audited-locomo-64-of-the-answer
48. locomo-audit repository. https://github.com/dial481/locomo-audit
49. Sen, Kasturi, Lumer, Gulati, Subbiah. "Is Grep All You Need? How Agent Harnesses Reshape Agentic Search." arXiv 2605.15184. https://arxiv.org/abs/2605.15184
50. Yang, Shi, Zhao. "Forget Freely, Grep Later: Lossless, Index-Free Memory for Long-Horizon LLM Agents." arXiv 2611.25123. https://arxiv.org/abs/2611.25123
51. Zhao et al. "LMEB: Long-horizon Memory Embedding Benchmark." arXiv 2603.12572. https://arxiv.org/abs/2603.12572
52. Hong, Troynikov, Huber. "Context Rot: How Increasing Input Tokens Impacts LLM Performance." Chroma technical report, 2025-07-14. https://www.trychroma.com/research/context-rot
53. Anthropic. "Introducing Contextual Retrieval." 2024-09-19. https://www.anthropic.com/news/contextual-retrieval
54. sqlite-vec README and licences. https://github.com/asg017/sqlite-vec
55. Garcia. "Introducing sqlite-vec v0.1.0." 2024-08-01. https://alexgarcia.xyz/blog/2024/sqlite-vec-stable-release/index.html
56. SQLite FTS5 documentation. https://www.sqlite.org/fts5.html
57. Cormack, Clarke, Büttcher. "Reciprocal Rank Fusion outperforms Condorcet and individual Rank Learning Methods." SIGIR 2009. http://cormack.uwaterloo.ca/cormacksigir09-rrf.pdf
58. EmbeddingGemma model card, https://huggingface.co/google/embeddinggemma-300m ; Vera et al., arXiv 2509.20354. https://arxiv.org/abs/2509.20354
59. Qwen3-Embedding-0.6B model card, https://huggingface.co/Qwen/Qwen3-Embedding-0.6B ; Zhang et al., arXiv 2506.05176. https://arxiv.org/abs/2506.05176
60. Sumers, Yao, Narasimhan, Griffiths. "Cognitive Architectures for Language Agents." arXiv 2309.02427. https://arxiv.org/abs/2309.02427
61. Park et al. "Generative Agents: Interactive Simulacra of Human Behavior." arXiv 2304.03442. https://arxiv.org/abs/2304.03442 (read via https://ar5iv.labs.arxiv.org/html/2304.03442)
62. Gao, Taymanov, Salinas, Mineiro, Misra. "Aligning LLM Agents by Learning Latent Preference from User Edits." arXiv 2404.15269. https://arxiv.org/abs/2404.15269
63. Zhang et al. "A Survey on the Memory Mechanism of Large Language Model based Agents." arXiv 2404.13501. https://arxiv.org/abs/2404.13501
64. Hu et al. "Memory in the Age of AI Agents." arXiv 2512.13564. https://arxiv.org/abs/2512.13564
65. Du et al. "Rethinking Memory in LLM based Agents: Representations, Operations, and Emerging Topics." arXiv 2505.00675. https://arxiv.org/abs/2505.00675
66. Wu et al. "From Human Memory to AI Memory: A Survey on Memory Mechanisms in the Era of LLMs." arXiv 2504.15965. https://arxiv.org/abs/2504.15965
67. Shinn et al. "Reflexion: Language Agents with Verbal Reinforcement Learning." arXiv 2303.11366. https://arxiv.org/abs/2303.11366
68. Wang et al. "Voyager: An Open-Ended Embodied Agent with Large Language Models." arXiv 2305.16291. https://arxiv.org/abs/2305.16291
69. Zhong et al. "MemoryBank: Enhancing Large Language Models with Long-Term Memory." arXiv 2305.10250. https://arxiv.org/abs/2305.10250
70. Zhao et al. "ExpeL: LLM Agents Are Experiential Learners." AAAI 2024. arXiv 2308.10144. https://arxiv.org/abs/2308.10144
71. Wang, Mao, Fried, Neubig. "Agent Workflow Memory." arXiv 2409.07429. https://arxiv.org/abs/2409.07429
72. Suzgun et al. "Dynamic Cheatsheet: Test-Time Learning with Adaptive Memory." arXiv 2504.07952. https://arxiv.org/abs/2504.07952
73. Zhang et al. "Agentic Context Engineering: Evolving Contexts for Self-Improving Language Models." ICLR 2026. arXiv 2510.04618. https://arxiv.org/abs/2510.04618
74. Ouyang et al. "ReasoningBank: Scaling Agent Self-Evolving with Reasoning Memory." ICLR 2026. arXiv 2509.25140. https://arxiv.org/abs/2509.25140
75. Fang et al. "Memp: Exploring Agent Procedural Memory." ACL 2026 Findings. arXiv 2508.06433. https://arxiv.org/abs/2508.06433
76. Gutiérrez et al. "From RAG to Memory: Non-Parametric Continual Learning for Large Language Models." ICML 2025. arXiv 2502.14802. https://arxiv.org/abs/2502.14802 ; and "HippoRAG," NeurIPS 2024, arXiv 2405.14831.
77. Vahdat, Vaezipoor. "Decision Context: Persistent Behavioral Learning for AI Agents." arXiv 2611.08644. https://arxiv.org/abs/2611.08644
78. Jiang et al. "Know Me, Respond to Me…" (PersonaMem), COLM 2025, arXiv 2504.14225 ; "PersonaMem-v2…", arXiv 2512.06688. https://arxiv.org/abs/2512.06688
79. Zhao et al. "Do LLMs Recognize Your Preferences? Evaluating Personalized Preference Following in LLMs." ICLR 2025. arXiv 2502.09597. https://arxiv.org/abs/2502.09597
80. Li et al. "Locomo-Plus: Beyond-Factual Cognitive Memory Evaluation Framework for LLM Agents." arXiv 2602.10715. https://arxiv.org/abs/2602.10715
81. Zhao et al. "AMA-Bench: Evaluating Long-Horizon Memory for Agentic Applications." arXiv 2602.22769. https://arxiv.org/abs/2602.22769
82. Ai et al. "MemoryBench: A Benchmark for Memory and Continual Learning in LLM Systems." arXiv 2510.17281. https://arxiv.org/abs/2510.17281
83. Tan et al. "MemBench: Towards More Comprehensive Evaluation on the Memory of LLM-based Agents." ACL 2025 Findings. arXiv 2506.21605. https://arxiv.org/abs/2506.21605
84. Rehberger. "Spyware Injection Into Your ChatGPT's Long-Term Memory (SpAIware)." 2024-09-20. https://embracethered.com/blog/posts/2024/chatgpt-macos-app-persistent-data-exfiltration/
85. Dash et al. "From Untrusted Input to Trusted Memory: A Systematic Study of Memory Poisoning Attacks in LLM Agents." arXiv 2606.04329. https://arxiv.org/abs/2606.04329
86. Pulipaka et al. "Hidden in Memory: Sleeper Memory Poisoning in LLM Agents." arXiv 2605.15338. https://arxiv.org/abs/2605.15338
87. Gadgil, Alexander, Sunku, Roesner. "Bad Memory: Evaluating Prompt Injection Risks from Memory in Agentic Systems." arXiv 2607.14611. https://arxiv.org/abs/2607.14611
88. Gao et al. "MemPoison: Uncovering Persistent Memory Threats and Structural Blind Spots in LLM Agents." arXiv 2607.14651. https://arxiv.org/abs/2607.14651
89. Chen et al. "AgentPoison: Red-teaming LLM Agents via Poisoning Memory or Knowledge Bases." arXiv 2407.12784. https://arxiv.org/abs/2407.12784
90. Dong et al. "Memory Injection Attacks on LLM Agents via Query-Only Interaction." arXiv 2503.03704. https://arxiv.org/abs/2503.03704
91. Debenedetti et al. "Defeating Prompt Injections by Design." arXiv 2503.18813. https://arxiv.org/abs/2503.18813
92. Johnson et al. "AIM: A Privacy-Aware Interoperable Memory Framework for Multi-Agent Multi-User LLM Systems." arXiv 2609.12320. https://arxiv.org/abs/2609.12320
93. Hu et al. "EverMemOS: A Self-Organizing Memory Operating System for Structured Long-Horizon Reasoning." arXiv 2601.02163. https://arxiv.org/abs/2601.02163
94. Fang et al. "LightMem: Lightweight and Efficient Memory-Augmented Generation." ICLR 2026. arXiv 2510.18866. https://arxiv.org/abs/2510.18866
95. Liu et al. "SimpleMem: Efficient Lifelong Memory for LLM Agents." arXiv 2601.02553. https://arxiv.org/abs/2601.02553
96. Wang et al. "Mem-α: Learning Memory Construction via Reinforcement Learning." arXiv 2509.25911. https://arxiv.org/abs/2509.25911
97. Wang, Chen. "MIRIX: Multi-Agent Memory System for LLM-Based Agents." arXiv 2507.07957. https://arxiv.org/abs/2507.07957
98. Liao et al. "LeanMem: Simple and Efficient Long-Term Memory for LLM Agents." arXiv 2608.03463. https://arxiv.org/abs/2608.03463
99. Chen, Paracha. "Leto: Utility-Centric Agent Memory." arXiv 2611.33005. https://arxiv.org/abs/2611.33005
100. Wu, Zhu. "Agent Zero Memory: Provenance-Aware Long-Term Memory for LLM Agents." arXiv 2608.29606. https://arxiv.org/abs/2608.29606
101. GitHub REST API repository metadata (licence SPDX id, stars, pushed_at, open issues), e.g. https://api.github.com/repos/mem0ai/mem0 ; queried for each repository named in §2.
102. Ji, Li, Hooi. "Memory is Reconstructed, Not Retrieved: Graph Memory for LLM Agents." ICML 2026. arXiv 2606.06036. https://arxiv.org/abs/2606.06036
103. Wang. "Mnemon: Raw Records, Fast Judgments, Slow Thoughts." arXiv 2609.36059. https://arxiv.org/abs/2609.36059
104. Pink et al. "Position: Episodic Memory is the Missing Piece for Long-Term LLM Agents." arXiv 2502.06975. https://arxiv.org/abs/2502.06975
105. Xu et al. "Knowledge Conflicts for LLMs: A Survey." arXiv 2403.08319. https://arxiv.org/abs/2403.08319
106. Salemi, Mysore, Bendersky, Zamani. "LaMP: When Large Language Models Meet Personalization." arXiv 2304.11406. https://arxiv.org/abs/2304.11406
107. Liu et al. "Lost in the Middle: How Language Models Use Long Contexts." TACL. arXiv 2307.03172. https://arxiv.org/abs/2307.03172
