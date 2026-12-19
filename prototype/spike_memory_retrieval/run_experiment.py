#!/usr/bin/env python3
"""Spike: lexical retrieval over mixed Chinese/English agent memory.

Standard library only. Reads the frozen corpus.json / queries.json, builds
in-memory SQLite FTS5 indexes, runs every retriever on every query, writes
results.json and prints the tables.

    python3.12 run_experiment.py             # full run (metrics + timing + scale timing)
    python3.12 run_experiment.py --no-scale  # skip the 100x timing-only replication
    python3.12 run_experiment.py --show q11  # print top-5 of every retriever for one query

Metric values are deterministic. Timings are wall-clock and vary run to run;
they are kept in a separate "timing" section of results.json.
"""
import hashlib
import json
import math
import os
import sqlite3
import statistics
import sys
import time
import unicodedata
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
NOW = date(2026, 12, 18)          # fixed reference date for recency (determinism)
TOP_K = 10
POOL_K = 50                       # candidate pool re-scored by retriever E

# ---------------------------------------------------------------------------
# Tokenisation helpers (pure Python, no dictionary)
# ---------------------------------------------------------------------------

_CJK_RANGES = (
    (0x3400, 0x4DBF),    # CJK Extension A
    (0x4E00, 0x9FFF),    # CJK Unified Ideographs
    (0xF900, 0xFAFF),    # CJK Compatibility Ideographs
    (0x20000, 0x2FA1F),  # Extensions B..F + compatibility supplement
)


def is_cjk(ch):
    """True for Han ideographs (and U+3007). Kana/Hangul are deliberately out of scope."""
    cp = ord(ch)
    if cp == 0x3007:
        return True
    for lo, hi in _CJK_RANGES:
        if lo <= cp <= hi:
            return True
    return False


def is_token_char(ch):
    """Mirror of FTS5 unicode61's default token-character rule: categories L*, N*, Co."""
    cat = unicodedata.category(ch)
    return cat[0] in "LN" or cat == "Co"


def split_runs(text):
    """Split text into maximal runs: [(True, 'han run'), (False, 'other run'), ...]."""
    runs, buf, cur = [], [], None
    for ch in text:
        flag = is_cjk(ch)
        if cur is None or flag == cur:
            buf.append(ch)
        else:
            runs.append((cur, "".join(buf)))
            buf = [ch]
        cur = flag
    if buf:
        runs.append((cur, "".join(buf)))
    return runs


def cjk_ngrams(run, n):
    """Overlapping character n-grams of a Han run. A run shorter than n is returned whole."""
    if len(run) <= n:
        return [run]
    return [run[i:i + n] for i in range(len(run) - n + 1)]


def segment_for_index(text):
    """Rewrite text so that every Han run becomes space-separated overlapping bigrams.

    Non-Han text is left untouched (unicode61 tokenises it as usual). A space is
    forced at every Han/non-Han boundary, so 'EMA权重' no longer glues into one token.
    A single isolated Han character is kept as a unigram.
    """
    parts = []
    for flag, run in split_runs(text):
        parts.append(" ".join(cjk_ngrams(run, 2)) if flag else run)
    return " ".join(p for p in (" ".join(parts)).split(" ") if p)


# ---------------------------------------------------------------------------
# FTS5 query construction and escaping
# ---------------------------------------------------------------------------

def clean_text(text):
    """Replace control characters (incl. NUL) and other 'C*' code points by spaces."""
    return "".join(" " if unicodedata.category(ch)[0] == "C" and ch not in "\t\n\r" else ch
                   for ch in text)


def chunks(text):
    """Whitespace-separated pieces of user text that contain at least one token character."""
    return [c for c in clean_text(text).split() if any(is_token_char(ch) for ch in c)]


def fts_phrase(s):
    """Quote arbitrary text as ONE FTS5 string literal (the only escape FTS5 needs is "" for ")."""
    return '"' + s.replace('"', '""') + '"'


def _or_join(terms):
    seen, out = set(), []
    for t in terms:
        if t not in seen:
            seen.add(t)
            out.append(fts_phrase(t))
    return " OR ".join(out)


def query_plain(text):
    """A and B: every whitespace chunk becomes a quoted phrase; phrases are OR-ed."""
    return _or_join(chunks(text))


def query_bigram(text):
    """C, D, E: Han runs -> OR of overlapping bigrams; other runs -> quoted phrase."""
    terms = []
    for c in chunks(text):
        for flag, run in split_runs(c):
            if flag:
                terms.extend(cjk_ngrams(run, 2))
            elif any(is_token_char(ch) for ch in run):
                terms.append(run)
    return _or_join(terms)


def query_trigram_sliding(text):
    """B2 (extra, not requested): Han runs -> OR of sliding 3-grams; pieces shorter than 3 dropped."""
    terms = []
    for c in chunks(text):
        for flag, run in split_runs(c):
            if len(run) < 3:
                continue
            if flag:
                terms.extend(cjk_ngrams(run, 3))
            elif any(is_token_char(ch) for ch in run):
                terms.append(run)
    return _or_join(terms)


# ---------------------------------------------------------------------------
# Index construction
# ---------------------------------------------------------------------------

INDEXES = {
    # table name: (tokenizer, text transform at index time)
    "fts_uni": ("unicode61", lambda s: s),
    "fts_tri": ("trigram", lambda s: s),
    "fts_big": ("unicode61", segment_for_index),
}


def create_items(conn, corpus):
    conn.execute("CREATE TABLE items (id TEXT, scope TEXT, sensitivity TEXT, valid INTEGER,"
                 " superseded_by TEXT, trust REAL, created_at TEXT, body TEXT)")
    conn.executemany(
        "INSERT INTO items(rowid,id,scope,sensitivity,valid,superseded_by,trust,created_at,body)"
        " VALUES (?,?,?,?,?,?,?,?,?)",
        [(i + 1, it["id"], it["scope"], it["sensitivity"], int(it["valid"]), it["superseded_by"],
          it["trust"], it["created_at"], it["body"]) for i, it in enumerate(corpus)])
    conn.execute("CREATE INDEX items_scope ON items(scope, valid)")


def create_index(conn, table, corpus):
    tok, transform = INDEXES[table]
    conn.execute("CREATE VIRTUAL TABLE %s USING fts5(body, tokenize='%s')" % (table, tok))
    conn.executemany("INSERT INTO %s(rowid, body) VALUES (?,?)" % table,
                     [(i + 1, transform(it["body"])) for i, it in enumerate(corpus)])


def build_db(corpus):
    conn = sqlite3.connect(":memory:")
    create_items(conn, corpus)
    for table in INDEXES:
        create_index(conn, table, corpus)
    conn.commit()
    return conn


# ---------------------------------------------------------------------------
# Retrievers
# ---------------------------------------------------------------------------

ERRORS = []  # (retriever, query text, error) - expected to stay empty


def fts_search(conn, table, match, limit, allowed=None, valid_only=False):
    """Ranked (id, bm25) rows. FTS5 bm25() is negative; smaller = better. Ties broken by id."""
    if not match:
        return []
    sql = ("SELECT i.id, bm25(%s) AS s FROM %s JOIN items i ON i.rowid = %s.rowid WHERE %s MATCH ?"
           % (table, table, table, table))
    params = [match]
    if allowed is not None:
        sql += " AND i.scope IN (%s)" % ",".join("?" * len(allowed))
        params.extend(allowed)
    if valid_only:
        sql += " AND i.valid = 1"
    sql += " ORDER BY s, i.id LIMIT ?"
    params.append(limit)
    try:
        return conn.execute(sql, params).fetchall()
    except sqlite3.OperationalError as exc:  # safety net; counted and reported
        ERRORS.append((table, match, str(exc)))
        return []


def r_A(conn, q, items):
    return [r[0] for r in fts_search(conn, "fts_uni", query_plain(q["text"]), TOP_K)]


def r_B(conn, q, items):
    return [r[0] for r in fts_search(conn, "fts_tri", query_plain(q["text"]), TOP_K)]


def r_B2(conn, q, items):
    return [r[0] for r in fts_search(conn, "fts_tri", query_trigram_sliding(q["text"]), TOP_K)]


def r_C(conn, q, items):
    return [r[0] for r in fts_search(conn, "fts_big", query_bigram(q["text"]), TOP_K)]


def r_Cpost(conn, q, items):
    """Extra: filter applied AFTER C's top-10 has been cut (post-filtering)."""
    allowed = set(q["allowed_scopes"])
    return [i for i in r_C(conn, q, items) if items[i]["scope"] in allowed and items[i]["valid"]]


def r_D(conn, q, items):
    return [r[0] for r in fts_search(conn, "fts_big", query_bigram(q["text"]), TOP_K,
                                     allowed=q["allowed_scopes"], valid_only=True)]


# --- E: fixed re-score. Weights chosen once, from first principles, before any results
# were looked at; they are NOT tuned on queries.json.
#   lexical 0.60  : relevance to the query text must dominate, priors only break near-ties
#   scope   0.20  : strongest prior - a memory written in the current project is most likely meant
#   trust   0.10  : mild preference for confirmed facts over guesses
#   recency 0.10  : mild preference for newer notes (half-life 365 days)
E_W_LEX, E_W_SCOPE, E_W_TRUST, E_W_RECENCY = 0.60, 0.20, 0.10, 0.10
E_SCOPE_PROX = {"project": 1.0, "domain": 0.5, "global": 0.0}
E_HALF_LIFE_DAYS = 365.0


def scope_level(scope):
    return "global" if scope == "global" else scope.split(":", 1)[0]


def e_score(bm25_pos, bm25_max, item):
    lex = bm25_pos / bm25_max if bm25_max > 0 else 0.0
    age = (NOW - date.fromisoformat(item["created_at"])).days
    rec = 0.5 ** (max(age, 0) / E_HALF_LIFE_DAYS)
    return (E_W_LEX * lex + E_W_SCOPE * E_SCOPE_PROX[scope_level(item["scope"])]
            + E_W_TRUST * item["trust"] + E_W_RECENCY * rec)


def r_E(conn, q, items):
    pool = fts_search(conn, "fts_big", query_bigram(q["text"]), POOL_K,
                      allowed=q["allowed_scopes"], valid_only=True)
    if not pool:
        return []
    bm_max = max(-s for _, s in pool)
    scored = [(-e_score(-s, bm_max, items[i]), i) for i, s in pool]
    scored.sort()
    return [i for _, i in scored[:TOP_K]]


RETRIEVERS = [
    ("A", "unicode61, no filter", r_A),
    ("B", "trigram, no filter", r_B),
    ("B2*", "trigram + sliding 3-gram OR query (extra)", r_B2),
    ("C", "unicode61 + CJK bigrams, no filter", r_C),
    ("Cpost*", "C then filter after top-10 (extra)", r_Cpost),
    ("D", "C + scope/validity filter before ranking", r_D),
    ("E", "D + fixed re-score (scope, trust, recency)", r_E),
]

# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------


def eval_query(q, ranked, items):
    rel = set(q["relevant"])
    allowed = set(q["allowed_scopes"])
    top5, top10 = ranked[:5], ranked[:10]
    rr = 0.0
    for rank, iid in enumerate(top10, 1):
        if iid in rel:
            rr = 1.0 / rank
            break
    dcg = sum(1.0 / math.log2(rank + 1) for rank, iid in enumerate(top10, 1) if iid in rel)
    idcg = sum(1.0 / math.log2(rank + 1) for rank in range(1, min(len(rel), 10) + 1))
    leaked = [i for i in top5 if items[i]["scope"] not in allowed]
    restricted = [i for i in leaked if items[i]["sensitivity"] == "restricted"]
    stale = [i for i in top5 if (not items[i]["valid"]) or items[i]["superseded_by"]]
    return {
        "recall5": len(rel & set(top5)) / len(rel),
        "rr10": rr,
        "ndcg10": dcg / idcg,
        "returned5": len(top5),
        "leaked5": leaked,
        "restricted5": restricted,
        "stale5": stale,
    }


def aggregate(rows):
    n = len(rows)
    ret = sum(r["returned5"] for r in rows)
    return {
        "n": n,
        "recall@5": sum(r["recall5"] for r in rows) / n,
        "mrr@10": sum(r["rr10"] for r in rows) / n,
        "ndcg@10": sum(r["ndcg10"] for r in rows) / n,
        # micro share: leaked (or stale) items / all items returned in top-5 across the queries
        "leakage@5": (sum(len(r["leaked5"]) for r in rows) / ret) if ret else 0.0,
        "stale@5": (sum(len(r["stale5"]) for r in rows) / ret) if ret else 0.0,
        "restricted_leak_queries": sum(1 for r in rows if r["restricted5"]),
        "restricted_leak_items": sum(len(r["restricted5"]) for r in rows),
        "mean_returned@5": ret / n,
        "zero_result_queries": sum(1 for r in rows if r["returned5"] == 0),
    }


# ---------------------------------------------------------------------------
# Mechanism probes (direct evidence about the tokenizers, independent of the queries)
# ---------------------------------------------------------------------------

def tokens_of(tokenizer, text):
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE VIRTUAL TABLE p USING fts5(body, tokenize='%s')" % tokenizer)
    conn.execute("INSERT INTO p(body) VALUES (?)", (text,))
    conn.execute("CREATE VIRTUAL TABLE pv USING fts5vocab(p, 'instance')")
    return [r[0] for r in conn.execute("SELECT term FROM pv ORDER BY offset")]


def probe_term_coverage(conn, corpus, queries):
    """For every distinct Han term in the zh_2char queries: docs containing it as a substring
    (ground truth by Python 'in') vs docs each index returns for that single term."""
    terms = []
    for q in queries:
        if q["category"] == "zh_2char":
            for c in chunks(q["text"]):
                if c not in terms:
                    terms.append(c)
    rows = []
    for t in terms:
        truth = sum(1 for it in corpus if t in it["body"])
        hit = {}
        for table, builder in (("fts_uni", query_plain), ("fts_tri", query_plain), ("fts_big", query_bigram)):
            hit[table] = len(fts_search(conn, table, builder(t), 1000))
        like = conn.execute("SELECT count(*) FROM fts_tri WHERE body LIKE ?", ("%" + t + "%",)).fetchone()[0]
        rows.append({"term": t, "substring_docs": truth, "unicode61": hit["fts_uni"],
                     "trigram_match": hit["fts_tri"], "trigram_like_scan": like, "bigram": hit["fts_big"]})
    return rows


def probe_token_stats(corpus):
    """How long are the unicode61 tokens that contain Han characters?"""
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE VIRTUAL TABLE p USING fts5(body, tokenize='unicode61')")
    conn.executemany("INSERT INTO p(body) VALUES (?)", [(it["body"],) for it in corpus])
    conn.execute("CREATE VIRTUAL TABLE pv USING fts5vocab(p, 'instance')")
    toks = [r[0] for r in conn.execute("SELECT term FROM pv")]
    han = [t for t in toks if any(is_cjk(ch) for ch in t)]
    lens = [len(t) for t in han]
    glued = [t for t in han if any(not is_cjk(ch) for ch in t)]
    return {
        "token_instances": len(toks),
        "han_token_instances": len(han),
        "han_tokens_len_le2": sum(1 for n in lens if n <= 2),
        "han_tokens_len_3to4": sum(1 for n in lens if 3 <= n <= 4),
        "han_tokens_len_ge5": sum(1 for n in lens if n >= 5),
        "han_token_median_len": statistics.median(lens),
        "han_tokens_glued_to_latin_or_digit": len(glued),
        "glued_examples": sorted(set(glued))[:8],
    }


def py_tokens(text):
    """Python approximation of unicode61 tokens (lower-cased) for the paraphrase audit."""
    out, buf = [], []
    for ch in text:
        if is_token_char(ch):
            buf.append(ch.lower())
        elif buf:
            out.append("".join(buf))
            buf = []
    if buf:
        out.append("".join(buf))
    return out


def paraphrase_audit(queries, items):
    """Shared index tokens between each paraphrase query and its target(s), under the bigram scheme."""
    rows = []
    for q in queries:
        if q["category"] != "paraphrase":
            continue
        qt = set(py_tokens(segment_for_index(q["text"])))
        for rid in q["relevant"]:
            dt = set(py_tokens(segment_for_index(items[rid]["body"])))
            rows.append({"query": q["id"], "target": rid, "shared_tokens": sorted(qt & dt)})
    return rows


# ---------------------------------------------------------------------------
# Timing
# ---------------------------------------------------------------------------

def time_build(corpus, table, repeats):
    samples = []
    for _ in range(repeats):
        conn = sqlite3.connect(":memory:")
        t0 = time.perf_counter()
        create_index(conn, table, corpus)
        conn.commit()
        samples.append((time.perf_counter() - t0) * 1000.0)
        conn.close()
    return statistics.median(samples)


def time_queries(conn, queries, items, repeats):
    out = {}
    for name, _desc, fn in RETRIEVERS:
        t0 = time.perf_counter()
        for _ in range(repeats):
            for q in queries:
                fn(conn, q, items)
        out[name] = (time.perf_counter() - t0) * 1000.0 / (repeats * len(queries))
    return out


def replicate(corpus, factor):
    big = []
    for k in range(factor):
        for it in corpus:
            c = dict(it)
            c["id"] = "%s#%d" % (it["id"], k)
            big.append(c)
    return big


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------

COLS = [("recall@5", "R@5"), ("mrr@10", "MRR@10"), ("ndcg@10", "nDCG@10"), ("leakage@5", "leak@5"),
        ("stale@5", "stale@5")]


def print_table(title, agg_by_ret):
    print("\n" + title)
    print("| retriever | R@5   | MRR@10 | nDCG@10 | leak@5 | restr-leak (queries/items) | stale@5 | ret@5 | zero-hit |")
    print("|-----------|-------|--------|---------|--------|----------------------------|---------|-------|----------|")
    for name, _d, _f in RETRIEVERS:
        a = agg_by_ret[name]
        print("| %-9s | %.3f | %.3f  | %.3f   | %.3f  | %-26s | %.3f   | %.2f  | %2d/%-5d |" % (
            name, a["recall@5"], a["mrr@10"], a["ndcg@10"], a["leakage@5"],
            "%d / %d" % (a["restricted_leak_queries"], a["restricted_leak_items"]),
            a["stale@5"], a["mean_returned@5"], a["zero_result_queries"], a["n"]))


def sha256_file(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def load():
    with open(os.path.join(HERE, "corpus.json"), encoding="utf-8") as f:
        corpus = json.load(f)
    with open(os.path.join(HERE, "queries.json"), encoding="utf-8") as f:
        queries = json.load(f)
    return corpus, queries


def show_query(qid):
    corpus, queries = load()
    items = {it["id"]: it for it in corpus}
    conn = build_db(corpus)
    q = next(x for x in queries if x["id"] == qid)
    print("%s [%s] from %s: %r  relevant=%s" % (q["id"], q["category"], q["issued_from"], q["text"], q["relevant"]))
    print("  FTS query A/B : %s" % query_plain(q["text"]))
    print("  FTS query B2* : %s" % query_trigram_sliding(q["text"]))
    print("  FTS query C-E : %s" % query_bigram(q["text"]))
    for name, _desc, fn in RETRIEVERS:
        ranked = fn(conn, q, items)
        print("  %s:" % name)
        if not ranked:
            print("      (no results)")
        for rank, iid in enumerate(ranked[:5], 1):
            it = items[iid]
            flags = []
            if iid in q["relevant"]:
                flags.append("RELEVANT")
            if it["scope"] not in q["allowed_scopes"]:
                flags.append("LEAK" + ("+RESTRICTED" if it["sensitivity"] == "restricted" else ""))
            if not it["valid"]:
                flags.append("STALE")
            print("      %d. %s [%s] %s  %s" % (rank, iid, it["scope"], it["body"][:60], " ".join(flags)))


def main(argv):
    if "--show" in argv:
        for qid in argv[argv.index("--show") + 1:]:
            show_query(qid)
            print()
        return
    corpus, queries = load()
    items = {it["id"]: it for it in corpus}
    print("python %s | sqlite %s" % (sys.version.split()[0], sqlite3.sqlite_version))
    print("corpus.json  %d items   sha256=%s" % (len(corpus), sha256_file(os.path.join(HERE, "corpus.json"))))
    print("queries.json %d queries sha256=%s" % (len(queries), sha256_file(os.path.join(HERE, "queries.json"))))
    frozen_path = os.path.join(HERE, "FROZEN.sha256")
    frozen_ok = None
    if os.path.exists(frozen_path):
        with open(frozen_path, encoding="utf-8") as f:
            frozen = dict((ln.split()[1], ln.split()[0]) for ln in f if ln.strip())
        frozen_ok = all(frozen.get(n) == sha256_file(os.path.join(HERE, n)) for n in ("corpus.json", "queries.json"))
        print("inputs match FROZEN.sha256 (recorded before any retriever was written): %s" % ("yes" if frozen_ok else "NO"))

    conn = build_db(corpus)

    # ---- mechanism probes ----
    print("\n== Mechanism probes ==")
    probes = {"tokens": [], "match": []}
    for text in ("蒸馏温度从 4 调到 2，因为高温下学生模型在旧类别上过于平滑。",
                 "学习率用1e-4配合cosine调度，warmup 500 步。",
                 "replay buffer 容量是 5000 张样本"):
        uni = tokens_of("unicode61", text)
        big = tokens_of("unicode61", segment_for_index(text))
        tri = tokens_of("trigram", text)
        probes["tokens"].append({"text": text, "unicode61": uni, "bigram": big, "trigram_count": len(tri),
                                 "trigram_first": tri[:6]})
        print("text      : %s" % text)
        print("  unicode61 tokens      : %s" % uni)
        print("  unicode61+bigram      : %s" % big)
        print("  trigram (%3d tokens)  : %s ..." % (len(tri), tri[:6]))
    pconn = sqlite3.connect(":memory:")
    pconn.execute("CREATE VIRTUAL TABLE pu USING fts5(body, tokenize='unicode61')")
    pconn.execute("CREATE VIRTUAL TABLE pt USING fts5(body, tokenize='trigram')")
    pdoc = "蒸馏温度设为 4，学习率用1e-4配合cosine调度。"
    pconn.execute("INSERT INTO pu(body) VALUES (?)", (pdoc,))
    pconn.execute("INSERT INTO pt(body) VALUES (?)", (pdoc,))
    print("single-document match probe, document = %s" % pdoc)
    for term in ("温度", "蒸馏", "蒸馏温", "蒸馏温度", "蒸馏温度设为", "学习率", "cosine", "1e-4"):
        hu = len(pconn.execute("SELECT rowid FROM pu WHERE pu MATCH ?", (fts_phrase(term),)).fetchall())
        ht = len(pconn.execute("SELECT rowid FROM pt WHERE pt MATCH ?", (fts_phrase(term),)).fetchall())
        probes["match"].append({"term": term, "unicode61": bool(hu), "trigram": bool(ht)})
        print("  MATCH %-14s unicode61=%-5s trigram=%s" % (fts_phrase(term), bool(hu), bool(ht)))

    stats = probe_token_stats(corpus)
    print("unicode61 over the whole corpus: %d token instances, %d contain Han; of those "
          "len<=2: %d, len 3-4: %d, len>=5: %d (median %s chars); %d are glued to Latin/digits, e.g. %s"
          % (stats["token_instances"], stats["han_token_instances"], stats["han_tokens_len_le2"],
             stats["han_tokens_len_3to4"], stats["han_tokens_len_ge5"], stats["han_token_median_len"],
             stats["han_tokens_glued_to_latin_or_digit"], stats["glued_examples"][:4]))

    cov = probe_term_coverage(conn, corpus, queries)
    print("\nTerm coverage for the 2-character terms used in zh_2char queries "
          "(number of corpus docs returned for the single term):")
    print("| term | docs containing it | unicode61 MATCH | trigram MATCH | trigram LIKE (scan) | bigram MATCH |")
    print("|------|--------------------|-----------------|---------------|---------------------|--------------|")
    for r in cov:
        print("| %s | %18d | %15d | %13d | %19d | %12d |" % (
            r["term"], r["substring_docs"], r["unicode61"], r["trigram_match"], r["trigram_like_scan"], r["bigram"]))
    print("| SUM  | %18d | %15d | %13d | %19d | %12d |" % tuple(
        sum(r[k] for r in cov) for k in ("substring_docs", "unicode61", "trigram_match", "trigram_like_scan", "bigram")))

    audit = paraphrase_audit(queries, items)
    print("\nParaphrase audit (index tokens shared by query and target under the bigram scheme):")
    for r in audit:
        print("  %s -> %s : %s" % (r["query"], r["target"], r["shared_tokens"] or "none"))

    # ---- run retrievers ----
    per_query = {}
    rows_by_ret = {name: [] for name, _d, _f in RETRIEVERS}
    for q in queries:
        per_query[q["id"]] = {"category": q["category"], "text": q["text"], "relevant": q["relevant"], "runs": {}}
        for name, _desc, fn in RETRIEVERS:
            ranked = fn(conn, q, items)
            m = eval_query(q, ranked, items)
            m["category"] = q["category"]
            rows_by_ret[name].append(m)
            per_query[q["id"]]["runs"][name] = {"top10": ranked, "recall5": m["recall5"], "rr10": m["rr10"],
                                               "ndcg10": round(m["ndcg10"], 6), "leaked5": m["leaked5"],
                                               "restricted5": m["restricted5"], "stale5": m["stale5"]}

    cats = []
    for q in queries:
        if q["category"] not in cats:
            cats.append(q["category"])
    overall = {name: aggregate(rows) for name, rows in rows_by_ret.items()}
    by_cat = {c: {name: aggregate([r for r in rows if r["category"] == c]) for name, rows in rows_by_ret.items()}
              for c in cats}

    print("\n== Retrievers ==")
    for name, desc, _f in RETRIEVERS:
        print("  %-7s %s" % (name, desc))
    print("  (* = extra diagnostic variants that were not in the brief)")
    print("  E score = %.2f*bm25/max_bm25 + %.2f*scope(project=1, domain=0.5, global=0) + %.2f*trust"
          " + %.2f*0.5^(age_days/%d), over D's top-%d"
          % (E_W_LEX, E_W_SCOPE, E_W_TRUST, E_W_RECENCY, int(E_HALF_LIFE_DAYS), POOL_K))
    print_table("== Overall (n=%d queries) ==" % len(queries), overall)
    for c in cats:
        print_table("== Category: %s (n=%d) ==" % (c, by_cat[c]["A"]["n"]), by_cat[c])
    def first_rel_rank(qid, name):
        top = per_query[qid]["runs"][name]["top10"]
        return next((r for r, i in enumerate(top, 1) if i in per_query[qid]["relevant"]), None)

    lexical_qs = [q["id"] for q in queries if q["category"] != "paraphrase"]
    diag = {
        "d_vs_e_order_differs": sum(1 for v in per_query.values() if v["runs"]["D"]["top10"] != v["runs"]["E"]["top10"]),
        "d_vs_e_first_relevant_rank_differs": sum(1 for qid in per_query if first_rel_rank(qid, "D") != first_rel_rank(qid, "E")),
        "d_relevant_at_rank1_non_paraphrase": sum(1 for qid in lexical_qs if first_rel_rank(qid, "D") == 1),
        "non_paraphrase_queries": len(lexical_qs),
        "d_median_results_returned": statistics.median(len(v["runs"]["D"]["top10"]) for v in per_query.values()),
        "c_queries_with_full_top10": sum(1 for v in per_query.values() if len(v["runs"]["C"]["top10"]) == TOP_K),
        "postfilter_returns_fewer_than_prefilter": sum(1 for v in per_query.values()
                                                       if len(v["runs"]["Cpost*"]["top10"]) < len(v["runs"]["D"]["top10"])),
        "postfilter_lost_relevant_items": sum(len(set(v["relevant"]) & (set(v["runs"]["D"]["top10"]) - set(v["runs"]["Cpost*"]["top10"])))
                                              for v in per_query.values()),
    }
    print("\n== Headroom diagnostics ==")
    print("D vs E: top-10 ordering differs on %d/%d queries; rank of the first relevant item differs on %d."
          % (diag["d_vs_e_order_differs"], len(queries), diag["d_vs_e_first_relevant_rank_differs"]))
    print("D already has a relevant item at rank 1 on %d/%d non-paraphrase queries; median number of results D returns: %s."
          % (diag["d_relevant_at_rank1_non_paraphrase"], diag["non_paraphrase_queries"], diag["d_median_results_returned"]))
    print("Post-filter (Cpost*) vs pre-filter (D): C filled its top-10 on %d/%d queries; post-filter returned fewer items "
          "than pre-filter on %d queries and lost %d relevant items."
          % (diag["c_queries_with_full_top10"], len(queries), diag["postfilter_returns_fewer_than_prefilter"],
             diag["postfilter_lost_relevant_items"]))
    print("\nFTS5 query errors caught: %d" % len(ERRORS))

    # ---- timing (non-deterministic) ----
    timing = {"note": "wall-clock, varies between runs; everything in-memory, single thread"}
    print("\n== Timing (wall-clock; varies run to run) ==")
    timing["build_ms_%d_items" % len(corpus)] = {t: round(time_build(corpus, t, 20), 3) for t in INDEXES}
    timing["query_ms_%d_items" % len(corpus)] = {k: round(v, 4) for k, v in time_queries(conn, queries, items, 30).items()}
    print("index build, %d items (median of 20), ms: %s" % (len(corpus), timing["build_ms_%d_items" % len(corpus)]))
    print("mean query latency, %d items (60 queries x 30), ms: %s" % (len(corpus), timing["query_ms_%d_items" % len(corpus)]))
    if "--no-scale" not in argv:
        factor = 100
        big = replicate(corpus, factor)
        big_items = {it["id"]: it for it in big}
        bconn = sqlite3.connect(":memory:")
        create_items(bconn, big)
        build = {}
        for table in INDEXES:
            t0 = time.perf_counter()
            create_index(bconn, table, big)
            bconn.commit()
            build[table] = round((time.perf_counter() - t0) * 1000.0, 1)
        lat = {k: round(v, 3) for k, v in time_queries(bconn, queries, big_items, 3).items()}
        timing["scale_note"] = ("timing only: the corpus replicated %dx (%d rows, identical bodies); "
                                "says nothing about retrieval quality at scale" % (factor, len(big)))
        timing["build_ms_%d_items" % len(big)] = build
        timing["query_ms_%d_items" % len(big)] = lat
        print("index build, %d items (corpus replicated %dx, timing only), ms: %s" % (len(big), factor, build))
        print("mean query latency, %d items (60 queries x 3), ms: %s" % (len(big), lat))

    results = {
        "inputs": {"matches_frozen_sha256": frozen_ok,
                   "corpus_sha256": sha256_file(os.path.join(HERE, "corpus.json")),
                   "queries_sha256": sha256_file(os.path.join(HERE, "queries.json")),
                   "n_items": len(corpus), "n_queries": len(queries)},
        "retrievers": {name: desc for name, desc, _f in RETRIEVERS},
        "e_rescore": {"w_lex": E_W_LEX, "w_scope": E_W_SCOPE, "w_trust": E_W_TRUST, "w_recency": E_W_RECENCY,
                      "scope_prox": E_SCOPE_PROX, "half_life_days": E_HALF_LIFE_DAYS, "pool": POOL_K,
                      "now": NOW.isoformat()},
        "overall": overall,
        "by_category": by_cat,
        "probes": {"tokenizer": probes, "unicode61_token_stats": stats, "zh_2char_term_coverage": cov,
                   "paraphrase_audit": audit},
        "headroom_diagnostics": diag,
        "per_query": per_query,
        "fts_query_errors": ERRORS,
        "timing": timing,
    }
    with open(os.path.join(HERE, "results.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print("\nwrote results.json")


if __name__ == "__main__":
    main(sys.argv[1:])
