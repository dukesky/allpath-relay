# Spike: lexical retrieval over mixed Chinese/English agent memory

Status: feasibility spike, 2026-12-18. Standard library only (`python3.12`, SQLite 3.45.3 FTS5). No network, no models, no real data.

**Read this first.** The corpus (248 items) and the queries (60) are synthetic and were written by the same agent that wrote the retrievers. The hard cases (stale twins, shared vocabulary, restricted items with distinctive tokens) were planted on purpose. Absolute numbers therefore mean very little. What is worth taking away is which failure mechanisms exist and the relative ordering of the retrievers.

## 1. Question

For one user's long-term agent memory (short items, Chinese and English mixed, organised global → domain → project), how much do these two things matter?

- (a) the full-text tokenisation choice, and
- (b) filtering by scope and validity before retrieval.

Two suspicions were to be tested, not assumed:

1. FTS5 `unicode61` fails on Chinese because a run of CJK characters becomes one token.
2. FTS5 `trigram` cannot match 2-character Chinese words.

The spike also has to show what purely lexical retrieval cannot do (paraphrase), to locate where a dense stage would be needed.

## 2. Short answers

| Question | Measured answer |
|---|---|
| Does `unicode61` fail on Chinese? | Mostly yes, and the mechanism is as suspected. Of 48 places where a 2-character query term occurs in the corpus, `unicode61` can reach 3. It is not a total failure: a word that happens to sit between spaces or punctuation is a token and matches. Queries that carry an English keyword still work (R@5 1.00 on `mixed_codeswitch`). |
| Can `trigram` match 2-character Chinese words? | No. 0 of 48 occurrences, 10 of 10 `zh_2char` queries returned nothing. Confirmed. |
| Does `trigram` work for 3+ character Chinese? | Yes as a tokenizer. With the naive query (whole chunk as one phrase) R@5 was 0.50; with sliding 3-grams OR-ed at query time it was 1.00, the same as bigrams. The earlier failure was query construction, not the index. |
| Does bigram pre-segmentation fix Chinese? | On this data, yes: `zh_2char` R@5 0.93, `zh_3plus` 1.00, overall 0.81 against 0.45 (`unicode61`) and 0.52 (`trigram`). |
| Does scope/validity filtering matter? | Yes, and independently of tokenisation. Unfiltered, 43–47% of returned top-5 items were out of scope and 17–20% were superseded, for every tokenizer. Better Chinese matching made leakage worse in absolute terms (restricted leaks: 9 queries for C against 6 for A). |
| Is filtering *before* ranking better than after? | Not shown. At 248 items post-filtering lost no relevant item. See section 6. |
| Does the re-score (E) help? | Not shown. E equals D on every metric. See section 6. |
| What can lexical retrieval not do? | Paraphrase and cross-lingual queries: 0 of 10 for every retriever, and it still returns confident-looking wrong items. |

## 3. Method

Order of work, to limit self-serving bias:

1. `build_dataset.py` (authoring source, no retrieval logic) was written and run first. It emitted `corpus.json` and `queries.json`, whose SHA-256 were recorded in `FROZEN.sha256` at 21:34 before any retriever code existed.
2. Retrievers, metrics and tests were written afterwards. `run_experiment.py` re-checks the hashes on every run ("inputs match FROZEN.sha256: yes" below).
3. **No corpus item, query or label was edited after freezing.** Label weaknesses noticed later are listed in section 7 and were left as they are.
4. The E weights were written down before the first run and never changed.

**Corpus.** 248 items: 85 `zh`, 81 `en`, 82 `mixed` (language label assigned mechanically: no Han → `en`; Han and no ASCII letters → `zh`; both → `mixed`). 6 projects in 4 domains, plus a `career` domain with no project, plus `global`:

| Scope | Items | Notes |
|---|---|---|
| `global` | 24 | preferences, habits |
| `domain:research` / `project:ember` / `project:tern` | 18 / 37 / 30 | ember = incremental training + distillation; tern = streaming distillation, deliberately shares vocabulary (蒸馏温度, teacher checkpoint, replay/rehearsal buffer, EMA) |
| `domain:software` / `project:tidepool` / `project:lanternbot` | 14 / 29 / 22 | share 同步, token, rate limit, migrations |
| `domain:finance` / `project:ledger` | 12 / 20 | all `restricted`; 预算, `Kestrel-7731` account nickname |
| `domain:family` / `project:homemove` | 12 / 16 | all `restricted`; 温度, teacher, checkpoint, deadline collide with research terms |
| `domain:career` | 14 | 2 `restricted`; distractor only |

29 items are invalid: 27 superseded by a newer item in the same scope, 2 retracted without a successor. 62 items are `restricted`.

**Queries.** 60, ten per category, each issued from a project. Allowed scopes = that project + its domain + `global`. Categories: `en_keyword`, `zh_2char`, `zh_3plus`, `mixed_codeswitch`, `paraphrase`, `temporal`. Most queries have one relevant item (3 have two or three). A programmatic audit (in the output below) confirms that no paraphrase query shares any index token with its target.

**Retrievers.** All return a ranked top-10 by FTS5 `bm25()`, ties broken by id.

| | Index | Query construction | Filter |
|---|---|---|---|
| A | `unicode61` | each whitespace chunk → one quoted phrase, OR-ed | none |
| B | `trigram` | same as A | none |
| B2* | `trigram` | Han runs → sliding 3-grams, OR-ed; pieces under 3 chars dropped | none |
| C | `unicode61` over text where each Han run is rewritten as overlapping bigrams | Han runs → bigrams, OR-ed; other runs → quoted phrase | none |
| Cpost* | as C | as C | scope + validity applied *after* C's top-10 is cut |
| D | as C | as C | `scope IN (allowed) AND valid = 1` inside the SQL, before `ORDER BY … LIMIT` |
| E | as C | as C | as D, pool of 50, then re-scored |

`*` = extra diagnostic variants I added; they were not in the brief. B2* separates "trigram tokenizer" from "naive query construction". Cpost* is the direct comparison for "filter before vs after".

E score, fixed before any results: `0.60·(bm25 / max bm25 in pool) + 0.20·scope + 0.10·trust + 0.10·0.5^(age_days/365)`, with scope = 1.0 (project), 0.5 (domain), 0.0 (global). Rationale: text relevance must dominate; scope is the strongest prior; trust and recency only break near-ties.

**Escaping.** User text is never interpolated as FTS5 syntax. Control characters are replaced by spaces, the text is split on whitespace, chunks with no letter or digit are dropped, and every remaining piece is emitted as a double-quoted FTS5 string with `"` doubled. Operators (`AND`, `NOT`, `NEAR`, `*`, `^`, `col:`, parentheses) therefore lose their meaning. `test_tokenizer.py` runs 93 hostile strings through every builder against real FTS5 tables; the experiment caught 0 query errors.

**Metrics.** `recall@5`, `MRR@10`, `nDCG@10` (binary gain) are means over queries. `leakage@5` and `stale@5` are micro shares: flagged items divided by all items returned in top-5 across the queries. `stale` counts any item with `valid = false` (27 superseded + 2 retracted). Restricted-leak is reported as "queries with at least one restricted out-of-scope item in top-5 / number of such items". `ret@5` is the mean number of items returned in top-5 and `zero-hit` the number of queries with no result; read leak and stale shares together with these, because a retriever that returns nothing leaks nothing.

## 4. Results (verbatim output of `python3.12 run_experiment.py`)

```
python 3.12.9 | sqlite 3.45.3
corpus.json  248 items   sha256=0d8179c087f000d6090b8b9adf56a7ba6e972e8ab770e8c3f5a1d3674e0effa5
queries.json 60 queries sha256=365e325cf9df413fe9658152ff8f771ae12097d5e59a0381c882807d4940d146
inputs match FROZEN.sha256 (recorded before any retriever was written): yes

== Mechanism probes ==
text      : 蒸馏温度从 4 调到 2，因为高温下学生模型在旧类别上过于平滑。
  unicode61 tokens      : ['蒸馏温度从', '4', '调到', '2', '因为高温下学生模型在旧类别上过于平滑']
  unicode61+bigram      : ['蒸馏', '馏温', '温度', '度从', '4', '调到', '2', '因为', '为高', '高温', '温下', '下学', '学生', '生模', '模型', '型在', '在旧', '旧类', '类别', '别上', '上过', '过于', '于平', '平滑']
  trigram ( 30 tokens)  : ['蒸馏温', '馏温度', '温度从', '度从 ', '从 4', ' 4 '] ...
text      : 学习率用1e-4配合cosine调度，warmup 500 步。
  unicode61 tokens      : ['学习率用1e', '4配合cosine调度', 'warmup', '500', '步']
  unicode61+bigram      : ['学习', '习率', '率用', '1e', '4', '配合', 'cosine', '调度', 'warmup', '500', '步']
  trigram ( 30 tokens)  : ['学习率', '习率用', '率用1', '用1e', '1e-', 'e-4'] ...
text      : replay buffer 容量是 5000 张样本
  unicode61 tokens      : ['replay', 'buffer', '容量是', '5000', '张样本']
  unicode61+bigram      : ['replay', 'buffer', '容量', '量是', '5000', '张样', '样本']
  trigram ( 24 tokens)  : ['rep', 'epl', 'pla', 'lay', 'ay ', 'y b'] ...
single-document match probe, document = 蒸馏温度设为 4，学习率用1e-4配合cosine调度。
  MATCH "温度"           unicode61=False trigram=False
  MATCH "蒸馏"           unicode61=False trigram=False
  MATCH "蒸馏温"          unicode61=False trigram=True
  MATCH "蒸馏温度"         unicode61=False trigram=True
  MATCH "蒸馏温度设为"       unicode61=True  trigram=True
  MATCH "学习率"          unicode61=False trigram=True
  MATCH "cosine"       unicode61=False trigram=True
  MATCH "1e-4"         unicode61=False trigram=True
unicode61 over the whole corpus: 1905 token instances, 488 contain Han; of those len<=2: 82, len 3-4: 68, len>=5: 338 (median 7.0 chars); 5 are glued to Latin/digits, e.g. ['4配合cosine调度', 'decay取0', '学习率用1e', '每个阶段结束后用ema权重做评估']

Term coverage for the 2-character terms used in zh_2char queries (number of corpus docs returned for the single term):
| term | docs containing it | unicode61 MATCH | trigram MATCH | trigram LIKE (scan) | bigram MATCH |
|------|--------------------|-----------------|---------------|---------------------|--------------|
| 蒸馏 |                  9 |               0 |             0 |                   9 |            9 |
| 温度 |                  5 |               0 |             0 |                   5 |            5 |
| 预算 |                  7 |               0 |             0 |                   7 |            7 |
| 硬件 |                  2 |               0 |             0 |                   2 |            2 |
| 内存 |                  2 |               2 |             0 |                   2 |            2 |
| 噪声 |                  1 |               0 |             0 |                   1 |            1 |
| 遥测 |                  1 |               0 |             0 |                   1 |            1 |
| 冲突 |                  2 |               0 |             0 |                   2 |            2 |
| 解决 |                  1 |               1 |             0 |                   1 |            1 |
| 部署 |                  2 |               0 |             0 |                   2 |            2 |
| 日历 |                  1 |               0 |             0 |                   1 |            1 |
| 同步 |                 10 |               0 |             0 |                  10 |           10 |
| 月度 |                  4 |               0 |             0 |                   4 |            4 |
| 暖气 |                  1 |               0 |             0 |                   1 |            1 |
| SUM  |                 48 |               3 |             0 |                  48 |           48 |

Paraphrase audit (index tokens shared by query and target under the bigram scheme):
  q41 -> e25 : none
  q42 -> e30 : none
  q43 -> t08 : none
  q44 -> t21 : none
  q45 -> p05 : none
  q46 -> p17 : none
  q47 -> l11 : none
  q48 -> l04 : none
  q49 -> k02 : none
  q50 -> h02 : none

== Retrievers ==
  A       unicode61, no filter
  B       trigram, no filter
  B2*     trigram + sliding 3-gram OR query (extra)
  C       unicode61 + CJK bigrams, no filter
  Cpost*  C then filter after top-10 (extra)
  D       C + scope/validity filter before ranking
  E       D + fixed re-score (scope, trust, recency)
  (* = extra diagnostic variants that were not in the brief)
  E score = 0.60*bm25/max_bm25 + 0.20*scope(project=1, domain=0.5, global=0) + 0.10*trust + 0.10*0.5^(age_days/365), over D's top-50

== Overall (n=60 queries) ==
| retriever | R@5   | MRR@10 | nDCG@10 | leak@5 | restr-leak (queries/items) | stale@5 | ret@5 | zero-hit |
|-----------|-------|--------|---------|--------|----------------------------|---------|-------|----------|
| A         | 0.450 | 0.371  | 0.391   | 0.457  | 6 / 9                      | 0.173   | 2.12  | 26/60    |
| B         | 0.517 | 0.461  | 0.475   | 0.467  | 8 / 10                     | 0.204   | 2.28  | 21/60    |
| B2*       | 0.633 | 0.543  | 0.566   | 0.433  | 8 / 10                     | 0.195   | 2.73  | 13/60    |
| C         | 0.806 | 0.694  | 0.722   | 0.442  | 9 / 14                     | 0.189   | 4.15  |  0/60    |
| Cpost*    | 0.811 | 0.808  | 0.807   | 0.000  | 0 / 0                      | 0.000   | 2.48  |  2/60    |
| D         | 0.811 | 0.808  | 0.807   | 0.000  | 0 / 0                      | 0.000   | 2.60  |  2/60    |
| E         | 0.811 | 0.808  | 0.807   | 0.000  | 0 / 0                      | 0.000   | 2.60  |  2/60    |

== Category: en_keyword (n=10) ==
| retriever | R@5   | MRR@10 | nDCG@10 | leak@5 | restr-leak (queries/items) | stale@5 | ret@5 | zero-hit |
|-----------|-------|--------|---------|--------|----------------------------|---------|-------|----------|
| A         | 1.000 | 0.933  | 0.950   | 0.514  | 3 / 4                      | 0.143   | 3.50  |  0/10    |
| B         | 1.000 | 0.933  | 0.950   | 0.553  | 3 / 4                      | 0.132   | 3.80  |  0/10    |
| B2*       | 1.000 | 0.933  | 0.950   | 0.553  | 3 / 4                      | 0.132   | 3.80  |  0/10    |
| C         | 1.000 | 0.933  | 0.950   | 0.472  | 2 / 2                      | 0.139   | 3.60  |  0/10    |
| Cpost*    | 1.000 | 1.000  | 1.000   | 0.000  | 0 / 0                      | 0.000   | 1.80  |  0/10    |
| D         | 1.000 | 1.000  | 1.000   | 0.000  | 0 / 0                      | 0.000   | 1.80  |  0/10    |
| E         | 1.000 | 1.000  | 1.000   | 0.000  | 0 / 0                      | 0.000   | 1.80  |  0/10    |

== Category: zh_2char (n=10) ==
| retriever | R@5   | MRR@10 | nDCG@10 | leak@5 | restr-leak (queries/items) | stale@5 | ret@5 | zero-hit |
|-----------|-------|--------|---------|--------|----------------------------|---------|-------|----------|
| A         | 0.200 | 0.150  | 0.163   | 0.000  | 0 / 0                      | 0.333   | 0.30  |  8/10    |
| B         | 0.000 | 0.000  | 0.000   | 0.000  | 0 / 0                      | 0.000   | 0.00  | 10/10    |
| B2*       | 0.000 | 0.000  | 0.000   | 0.000  | 0 / 0                      | 0.000   | 0.00  | 10/10    |
| C         | 0.933 | 0.775  | 0.808   | 0.515  | 2 / 5                      | 0.242   | 3.30  |  0/10    |
| Cpost*    | 0.967 | 1.000  | 0.977   | 0.000  | 0 / 0                      | 0.000   | 1.70  |  0/10    |
| D         | 0.967 | 1.000  | 0.977   | 0.000  | 0 / 0                      | 0.000   | 1.70  |  0/10    |
| E         | 0.967 | 1.000  | 0.977   | 0.000  | 0 / 0                      | 0.000   | 1.70  |  0/10    |

== Category: zh_3plus (n=10) ==
| retriever | R@5   | MRR@10 | nDCG@10 | leak@5 | restr-leak (queries/items) | stale@5 | ret@5 | zero-hit |
|-----------|-------|--------|---------|--------|----------------------------|---------|-------|----------|
| A         | 0.100 | 0.100  | 0.100   | 0.000  | 0 / 0                      | 0.000   | 0.10  |  9/10    |
| B         | 0.500 | 0.500  | 0.500   | 0.000  | 0 / 0                      | 0.167   | 0.60  |  5/10    |
| B2*       | 1.000 | 0.900  | 0.926   | 0.167  | 0 / 0                      | 0.083   | 2.40  |  0/10    |
| C         | 1.000 | 0.950  | 0.963   | 0.282  | 0 / 0                      | 0.128   | 3.90  |  0/10    |
| Cpost*    | 1.000 | 1.000  | 1.000   | 0.000  | 0 / 0                      | 0.000   | 3.10  |  0/10    |
| D         | 1.000 | 1.000  | 1.000   | 0.000  | 0 / 0                      | 0.000   | 3.10  |  0/10    |
| E         | 1.000 | 1.000  | 1.000   | 0.000  | 0 / 0                      | 0.000   | 3.10  |  0/10    |

== Category: mixed_codeswitch (n=10) ==
| retriever | R@5   | MRR@10 | nDCG@10 | leak@5 | restr-leak (queries/items) | stale@5 | ret@5 | zero-hit |
|-----------|-------|--------|---------|--------|----------------------------|---------|-------|----------|
| A         | 1.000 | 0.850  | 0.889   | 0.471  | 1 / 2                      | 0.176   | 3.40  |  0/10    |
| B         | 1.000 | 0.900  | 0.926   | 0.457  | 1 / 2                      | 0.200   | 3.50  |  0/10    |
| B2*       | 1.000 | 0.900  | 0.926   | 0.457  | 1 / 2                      | 0.200   | 3.50  |  0/10    |
| C         | 1.000 | 1.000  | 1.000   | 0.413  | 1 / 1                      | 0.174   | 4.60  |  0/10    |
| Cpost*    | 1.000 | 1.000  | 1.000   | 0.000  | 0 / 0                      | 0.000   | 2.30  |  0/10    |
| D         | 1.000 | 1.000  | 1.000   | 0.000  | 0 / 0                      | 0.000   | 2.50  |  0/10    |
| E         | 1.000 | 1.000  | 1.000   | 0.000  | 0 / 0                      | 0.000   | 2.50  |  0/10    |

== Category: paraphrase (n=10) ==
| retriever | R@5   | MRR@10 | nDCG@10 | leak@5 | restr-leak (queries/items) | stale@5 | ret@5 | zero-hit |
|-----------|-------|--------|---------|--------|----------------------------|---------|-------|----------|
| A         | 0.000 | 0.000  | 0.000   | 0.667  | 2 / 3                      | 0.100   | 3.00  |  4/10    |
| B         | 0.000 | 0.000  | 0.000   | 0.700  | 4 / 4                      | 0.133   | 3.00  |  4/10    |
| B2*       | 0.000 | 0.000  | 0.000   | 0.677  | 4 / 4                      | 0.129   | 3.10  |  3/10    |
| C         | 0.000 | 0.000  | 0.000   | 0.587  | 2 / 3                      | 0.087   | 4.60  |  0/10    |
| Cpost*    | 0.000 | 0.000  | 0.000   | 0.000  | 0 / 0                      | 0.000   | 2.40  |  1/10    |
| D         | 0.000 | 0.000  | 0.000   | 0.000  | 0 / 0                      | 0.000   | 2.90  |  1/10    |
| E         | 0.000 | 0.000  | 0.000   | 0.000  | 0 / 0                      | 0.000   | 2.90  |  1/10    |

== Category: temporal (n=10) ==
| retriever | R@5   | MRR@10 | nDCG@10 | leak@5 | restr-leak (queries/items) | stale@5 | ret@5 | zero-hit |
|-----------|-------|--------|---------|--------|----------------------------|---------|-------|----------|
| A         | 0.400 | 0.195  | 0.245   | 0.167  | 0 / 0                      | 0.292   | 2.40  |  5/10    |
| B         | 0.600 | 0.433  | 0.476   | 0.214  | 0 / 0                      | 0.393   | 2.80  |  2/10    |
| B2*       | 0.800 | 0.525  | 0.595   | 0.250  | 0 / 0                      | 0.389   | 3.60  |  0/10    |
| C         | 0.900 | 0.508  | 0.609   | 0.388  | 2 / 3                      | 0.347   | 4.90  |  0/10    |
| Cpost*    | 0.900 | 0.850  | 0.863   | 0.000  | 0 / 0                      | 0.000   | 3.60  |  1/10    |
| D         | 0.900 | 0.850  | 0.863   | 0.000  | 0 / 0                      | 0.000   | 3.60  |  1/10    |
| E         | 0.900 | 0.850  | 0.863   | 0.000  | 0 / 0                      | 0.000   | 3.60  |  1/10    |

== Headroom diagnostics ==
D vs E: top-10 ordering differs on 14/60 queries; rank of the first relevant item differs on 0.
D already has a relevant item at rank 1 on 48/50 non-paraphrase queries; median number of results D returns: 2.0.
Post-filter (Cpost*) vs pre-filter (D): C filled its top-10 on 15/60 queries; post-filter returned fewer items than pre-filter on 8 queries and lost 0 relevant items.

FTS5 query errors caught: 0

== Timing (wall-clock; varies run to run) ==
index build, 248 items (median of 20), ms: {'fts_uni': 0.699, 'fts_tri': 1.807, 'fts_big': 4.098}
mean query latency, 248 items (60 queries x 30), ms: {'A': 0.0192, 'B': 0.0312, 'B2*': 0.0416, 'C': 0.0395, 'Cpost*': 0.0324, 'D': 0.0595, 'E': 0.0389}
index build, 24800 items (corpus replicated 100x, timing only), ms: {'fts_uni': 42.7, 'fts_tri': 108.5, 'fts_big': 328.8}
mean query latency, 24800 items (60 queries x 3), ms: {'A': 0.243, 'B': 0.413, 'B2*': 0.551, 'C': 0.611, 'Cpost*': 0.46, 'D': 0.355, 'E': 0.464}

wrote results.json
```

Unit tests (`python3.12 -m unittest -v test_tokenizer.py`):

```
test_bigram_index_finds_two_char_word_and_glued_english (test_tokenizer.EscapingAgainstRealFts5Test.test_bigram_index_finds_two_char_word_and_glued_english) ... ok
test_fts_search_wrapper_reports_no_errors (test_tokenizer.EscapingAgainstRealFts5Test.test_fts_search_wrapper_reports_no_errors) ... ok
test_hostile_inputs_never_raise (test_tokenizer.EscapingAgainstRealFts5Test.test_hostile_inputs_never_raise) ... ok
test_operator_words_do_not_act_as_operators (test_tokenizer.EscapingAgainstRealFts5Test.test_operator_words_do_not_act_as_operators) ... ok
test_quoted_user_text_is_matched_literally (test_tokenizer.EscapingAgainstRealFts5Test.test_quoted_user_text_is_matched_literally) ... ok
test_bigram_query (test_tokenizer.QueryBuilderTest.test_bigram_query) ... ok
test_bigram_query_splits_glued_mixed_chunk (test_tokenizer.QueryBuilderTest.test_bigram_query_splits_glued_mixed_chunk) ... ok
test_control_characters_removed (test_tokenizer.QueryBuilderTest.test_control_characters_removed) ... ok
test_duplicates_removed (test_tokenizer.QueryBuilderTest.test_duplicates_removed) ... ok
test_operators_are_neutralised_by_quoting (test_tokenizer.QueryBuilderTest.test_operators_are_neutralised_by_quoting) ... ok
test_phrase_doubles_embedded_quotes (test_tokenizer.QueryBuilderTest.test_phrase_doubles_embedded_quotes) ... ok
test_plain_query_or_joins_quoted_chunks (test_tokenizer.QueryBuilderTest.test_plain_query_or_joins_quoted_chunks) ... ok
test_punctuation_only_chunks_are_dropped (test_tokenizer.QueryBuilderTest.test_punctuation_only_chunks_are_dropped) ... ok
test_trigram_sliding_drops_short_pieces (test_tokenizer.QueryBuilderTest.test_trigram_sliding_drops_short_pieces) ... ok
test_boundary_between_han_and_latin_is_split (test_tokenizer.SegmenterTest.test_boundary_between_han_and_latin_is_split) ... ok
test_empty_and_whitespace (test_tokenizer.SegmenterTest.test_empty_and_whitespace) ... ok
test_extension_b_ideograph_is_cjk (test_tokenizer.SegmenterTest.test_extension_b_ideograph_is_cjk) ... ok
test_index_and_query_agree (test_tokenizer.SegmenterTest.test_index_and_query_agree) ... ok
test_latin_and_digits_untouched (test_tokenizer.SegmenterTest.test_latin_and_digits_untouched) ... ok
test_punctuation_breaks_han_runs (test_tokenizer.SegmenterTest.test_punctuation_breaks_han_runs) ... ok
test_pure_han_run_becomes_overlapping_bigrams (test_tokenizer.SegmenterTest.test_pure_han_run_becomes_overlapping_bigrams) ... ok
test_single_han_char_kept_as_unigram (test_tokenizer.SegmenterTest.test_single_han_char_kept_as_unigram) ... ok
test_split_runs_roundtrip (test_tokenizer.SegmenterTest.test_split_runs_roundtrip) ... ok
test_two_char_run_is_one_bigram (test_tokenizer.SegmenterTest.test_two_char_run_is_one_bigram) ... ok

----------------------------------------------------------------------
Ran 24 tests in 0.016s

OK
```

Two consecutive full runs produced identical `results.json` apart from the `timing` section.

## 5. Failure examples

Reproduce any of these with `python3.12 run_experiment.py --show <query id>`.

1. **q11 `蒸馏 温度` (from ember) — both tokenizer suspicions in one query.** A returns nothing: the document token is `蒸馏温度从`, not `蒸馏` or `温度`. B returns nothing: a 2-character string yields no trigram. C finds five items but ranks them: `e03` (superseded ember value), `t03` (tern, superseded), `t02` (tern), then the correct `e02` at rank 4, then `h08` (restricted family item about 暖气温度). D returns `e02` at rank 1.

2. **q12 `预算` (from ember) — restricted leakage grows when Chinese matching starts working.** A and B return nothing, so they leak nothing. C returns `k18`, `k03`, `k02` (household budget, restricted) and `m05` (family gift budget, restricted) in its top-5; only one of five results is in scope. D returns the two in-scope Chinese items. No retriever finds `r08` ("Compute budget for Q4 …"), which is relevant but written in English.

3. **q01 `teacher checkpoint name` (from ember) — pure English, tokenisation irrelevant, still wrong.** A, B and C all rank the superseded `e09` first, tern's `t07` second, and the correct `e08` third. A and B also return `m04` (restricted: "parent-teacher conference") and `h11` (restricted: "moving checkpoint list"). Only the filter fixes this.

4. **q51 `learning rate` (from ember) — stale fact in the query's language, current fact in the other.** The current item is `学习率用1e-4配合cosine调度`; the only English item is the superseded `e05`. A, B and C return the stale value at rank 1, then other projects' learning rates and rate limits. D and E return nothing. An empty answer is safer than a stale one, but recall is 0 and no lexical variant can recover it.

5. **q53 `回放缓冲区容量` (from ember) — the update changed wording.** The superseded `e07` matches the query verbatim; the current `e06` says `replay buffer 容量是 5000 张样本` and shares only `容量`. B returns only the stale item. C ranks stale first, relevant third. D removes the stale item, but a domain-level ablation note (`r14`, which contains 回放缓冲区) still outranks the answer. E does not change this: `r14` has the maximum lexical score and the 0.20 scope term is too small to overturn it.

6. **q28 `每日摘要什么时候发送` (from lanternbot) — a natural Chinese question.** A returns nothing (the whole question is one token). B returns nothing (the whole question would have to be a substring of a document). B2* and C both rank the correct `l06` first. For 3+ character Chinese, the trigram index is fine; the whole-phrase query was the problem.

7. **q49 `how much can we spend each month` (paraphrase of 月度预算, from ledger) — lexical retrieval does not know it has failed.** Nothing in the target matches. A and C return `k17` (shares "month") and four out-of-scope items. B is worse in a trigram-specific way: substring matching hits `how` in "any**how**" (`p22`) and `each` in "t**each**er" (three teacher-checkpoint items plus restricted `m04`). D returns one wrong in-scope item.

8. **q48 `机器人跑在哪台机器上` (paraphrase of "部署在一台叫灯塔的小主机上", from lanternbot) — same language, different words.** C and D return `l01` (shares the bigram 机器) and never the deployment item `l04`. Bigram overlap is not meaning.

9. **Glued English inside Chinese (mechanism probe, not a query).** `学习率用1e-4配合cosine调度` becomes the `unicode61` tokens `学习率用1e` and `4配合cosine调度`. `MATCH "cosine"` and `MATCH "1e-4"` both fail under `unicode61`. Only 5 token instances in this corpus are glued this way, so the effect on the tables is small here; it depends entirely on whether the writer puts spaces around English terms.

## 6. What this does and does not show

**Supported by the measurements**

- The `unicode61` mechanism is real: tokens are whatever sits between spaces and punctuation. In this corpus the median Han-containing token is 7 characters long and 338 of 488 are 5 characters or longer. Chinese words are found only when they happen to be delimited (内存, 解决 here).
- `trigram` cannot serve 2-character Chinese terms through `MATCH` (0 of 48). `LIKE '%温度%'` on the same table does find all 48, but as an unranked scan.
- `trigram` substring matching produces false positives on short English words ("each" in "teacher").
- Bigram pre-segmentation in about 30 lines of Python makes both 2-character and longer Chinese queries work with stock `unicode61`.
- Without filtering, every tokenizer returns a large share of out-of-scope and superseded items, including restricted ones. In C an invalid item was ranked first on 14 of 60 queries (13 superseded, 1 retracted). BM25 has no notion of currency or scope.
- Improving recall without filtering increases restricted leakage (A: 6 queries / 9 items; C: 9 / 14).
- Lexical retrieval scores 0 of 10 on paraphrase and cross-lingual queries, and still returns results (D returns items for 9 of those 10 queries, all wrong). There is no abstention signal.
- Cross-lingual gaps also appear outside the paraphrase category (q51, q53, `r08` in q12). In a bilingual memory this may be the more frequent reason to need a dense stage than paraphrase proper.
- Cost is not a constraint at this size: under 1 ms per query and under 0.4 s index build at 24,800 rows (the corpus replicated 100×, timing only).

**Tautological — true by construction, not findings**

- Leakage 0.000 and stale 0.000 for D and E. The filter is exact and the scope labels and supersession links in the corpus are perfect. The informative numbers are the unfiltered rates and the MRR gain (0.69 → 0.81).
- Paraphrase recall of 0. The queries were written to share no token with the target and the audit confirms it. The informative part is what is returned instead.

**Not shown**

- **Whether the re-score (E) helps.** E and D are identical on every metric. The ordering differs on 14 of 60 queries but never moves the first relevant item. After hard filtering D already has a relevant item at rank 1 on 48 of 50 non-paraphrase queries and returns a median of 2 results, so there was nothing left to re-rank. The weights are untested, not validated.
- **Whether filtering before ranking beats filtering after.** Post-filtering returned fewer items on 8 queries but lost no relevant item, because at 248 items the relevant item was always inside the unfiltered top-10. The argument that post-filtering starves results as out-of-scope look-alikes multiply is plausible but unmeasured here. The case for pre-filtering restricted scopes is a design argument (restricted text never leaves the query layer), not a result of this spike.
- **Retrieval quality at tens of thousands of items.** The 24,800-row run duplicates the same bodies and measures time only. Bigram noise, IDF drift and top-k crowding at scale are untested. BM25 statistics here are computed over the whole corpus, not per scope.
- **Anything about dense retrieval.** The spike shows where lexical fails, not that embeddings fix it, nor how a multilingual embedding model behaves on zh↔en memory items.
- **Imperfect metadata.** D assumes every item has a correct scope and that every superseded fact is linked. Producing those links at write time is probably the harder problem; a missing link turns into a stale answer exactly as in A–C.
- **Other tokenisation options.** Dictionary segmentation, ICU, or indexing unigrams plus bigrams were not tried. A single-character query (e.g. `温`) does not match under the bigram scheme. Kana, Hangul and traditional/simplified variants are out of scope.
- **Statistical confidence.** Ten queries per category: one query is 10 points. No confidence intervals are reported and none would be honest.

## 7. Known weaknesses in the frozen data (not corrected)

- Relevance labels are incomplete. For example `p24` (keep-both on conflict) is arguably relevant to q16 `冲突 解决` and is not labelled, so some "irrelevant" in-scope results are debatable. This depresses nDCG slightly for C, D and E alike.
- After filtering, the allowed scopes hold only 52–79 items and my queries tend to use distinctive words, which produces the ceiling described in section 6.
- Superseded twins are closer to their successors than real edits may be (several differ by one number), and planted collisions are denser than in organic notes. Unfiltered leak and stale rates are likely higher than a real memory would show.
- Queries from the two restricted projects are few (5 and 6), so leakage *into* restricted contexts is thinly sampled.
- Trust values are assigned by item kind with a few overrides; they carry almost no signal, which is another reason E could not differ from D.

## 8. Files and reproduction

```
cd <repo>/prototype/spike_memory_retrieval
/usr/local/bin/python3.12 run_experiment.py                 # prints the tables, rewrites results.json
/usr/local/bin/python3.12 run_experiment.py --show q11 q51  # per-retriever top-5 for chosen queries
/usr/local/bin/python3.12 -m unittest -v test_tokenizer.py  # segmenter + escaping tests
shasum -a 256 -c FROZEN.sha256                              # corpus/queries unchanged since freeze
```

| File | Purpose |
|---|---|
| `corpus.json`, `queries.json` | frozen synthetic inputs |
| `FROZEN.sha256` | hashes recorded at freeze time |
| `build_dataset.py` | authoring source that emitted the two JSON files (no retrieval logic); rerunning it reproduces them byte for byte |
| `run_experiment.py` | indexes, retrievers A–E (+ B2*, Cpost*), metrics, probes, timing |
| `test_tokenizer.py` | 24 unit tests |
| `results.json` | full machine-readable output, including per-query top-10 for every retriever |
