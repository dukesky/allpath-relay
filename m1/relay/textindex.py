"""Segmentation for full-text search over mixed Chinese/English text.

FTS5's unicode61 tokenizer treats a run of Han characters as one token, so two-character Chinese terms never
match (measured in prototype/spike_memory_retrieval). We index and query overlapping character bigrams instead.
"""
from __future__ import annotations

import unicodedata

_CJK_RANGES = ((0x3400, 0x4DBF), (0x4E00, 0x9FFF), (0xF900, 0xFAFF), (0x20000, 0x2FA1F))


def is_cjk(ch: str) -> bool:
    cp = ord(ch)
    return cp == 0x3007 or any(lo <= cp <= hi for lo, hi in _CJK_RANGES)


def _is_token_char(ch: str) -> bool:
    cat = unicodedata.category(ch)
    return cat[0] in "LN" or cat == "Co"


def tokens(text: str) -> list:
    """Lower-cased word tokens; each Han run becomes overlapping bigrams (a single Han character stays whole)."""
    text = unicodedata.normalize("NFKC", text or "").lower()
    out, word, han = [], [], []

    def flush_word():
        if word:
            out.append("".join(word))
            word.clear()

    def flush_han():
        if han:
            run = "".join(han)
            out.extend([run] if len(run) <= 2 else [run[i:i + 2] for i in range(len(run) - 1)])
            han.clear()

    for ch in text:
        if is_cjk(ch):
            flush_word()
            han.append(ch)
        elif _is_token_char(ch):
            flush_han()
            word.append(ch)
        else:
            flush_word()
            flush_han()
    flush_word()
    flush_han()
    return out


def segment(text: str) -> str:
    """Text to store in the FTS column."""
    return " ".join(tokens(text))


def match_query(text: str) -> str:
    """An FTS5 MATCH expression: OR over quoted tokens. Empty string when nothing is searchable."""
    seen, terms = set(), []
    for tok in tokens(text):
        if tok not in seen:
            seen.add(tok)
            terms.append('"' + tok.replace('"', '""') + '"')
    return " OR ".join(terms)


def norm(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text or "").lower().split())


def contains(text: str, needle: str) -> bool:
    """Substring for Han needles; whole-word match for ASCII needles (so 'cat' does not match 'catchup')."""
    t, n = norm(text), norm(needle)
    if not n:
        return False
    if any(is_cjk(c) for c in n):
        return n in t
    start = 0
    while True:
        i = t.find(n, start)
        if i < 0:
            return False
        before = t[i - 1] if i else " "
        after = t[i + len(n)] if i + len(n) < len(t) else " "
        if not (before.isalnum() and before.isascii()) and not (after.isalnum() and after.isascii()):
            return True
        start = i + 1
