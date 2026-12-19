#!/usr/bin/env python3
"""Unit tests for the CJK bigram segmenter and FTS5 query escaping.

    python3.12 -m unittest -v test_tokenizer.py
"""
import sqlite3
import unittest

import run_experiment as rx


class SegmenterTest(unittest.TestCase):
    def test_pure_han_run_becomes_overlapping_bigrams(self):
        self.assertEqual(rx.segment_for_index("蒸馏温度"), "蒸馏 馏温 温度")

    def test_two_char_run_is_one_bigram(self):
        self.assertEqual(rx.segment_for_index("温度"), "温度")

    def test_single_han_char_kept_as_unigram(self):
        self.assertEqual(rx.segment_for_index("步"), "步")
        self.assertEqual(rx.cjk_ngrams("步", 2), ["步"])

    def test_boundary_between_han_and_latin_is_split(self):
        self.assertEqual(rx.segment_for_index("用EMA权重做评估"), "用 EMA 权重 重做 做评 评估")

    def test_latin_and_digits_untouched(self):
        self.assertEqual(rx.segment_for_index("warmup 500 steps, lr=1e-4"), "warmup 500 steps, lr=1e-4")

    def test_punctuation_breaks_han_runs(self):
        # the full-width comma is not Han, so no bigram spans it
        self.assertEqual(rx.segment_for_index("设为4，权重衰减"), "设为 4， 权重 重衰 衰减")
        self.assertNotIn("4权", rx.segment_for_index("设为4，权重衰减"))

    def test_empty_and_whitespace(self):
        self.assertEqual(rx.segment_for_index(""), "")
        self.assertEqual(rx.segment_for_index("   "), "")

    def test_extension_b_ideograph_is_cjk(self):
        self.assertTrue(rx.is_cjk("\U00020000"))
        self.assertFalse(rx.is_cjk("か"))   # kana is out of scope by design
        self.assertFalse(rx.is_cjk("a"))

    def test_split_runs_roundtrip(self):
        text = "把temperature调到4，再跑一遍"
        self.assertEqual("".join(run for _flag, run in rx.split_runs(text)), text)

    def test_index_and_query_agree(self):
        # every bigram produced for a query substring must exist among the index tokens
        doc = "回放缓冲区容量是两千张样本，随机采样。"
        index_tokens = set(rx.segment_for_index(doc).split())
        for gram in rx.cjk_ngrams("缓冲区容量", 2):
            self.assertIn(gram, index_tokens)


class QueryBuilderTest(unittest.TestCase):
    def test_phrase_doubles_embedded_quotes(self):
        self.assertEqual(rx.fts_phrase('say "hi"'), '"say ""hi"""')

    def test_plain_query_or_joins_quoted_chunks(self):
        self.assertEqual(rx.query_plain("蒸馏 温度"), '"蒸馏" OR "温度"')

    def test_operators_are_neutralised_by_quoting(self):
        self.assertEqual(rx.query_plain("cats AND NOT dogs"), '"cats" OR "AND" OR "NOT" OR "dogs"')

    def test_punctuation_only_chunks_are_dropped(self):
        self.assertEqual(rx.query_plain('??? -- "" () *'), "")
        self.assertEqual(rx.query_bigram("！！！ ……"), "")

    def test_bigram_query(self):
        self.assertEqual(rx.query_bigram("蒸馏温度现在"), '"蒸馏" OR "馏温" OR "温度" OR "度现" OR "现在"')
        self.assertEqual(rx.query_bigram("EMA decay 取多少"), '"EMA" OR "decay" OR "取多" OR "多少"')

    def test_bigram_query_splits_glued_mixed_chunk(self):
        self.assertEqual(rx.query_bigram("用cosine调度"), '"用" OR "cosine" OR "调度"')

    def test_duplicates_removed(self):
        self.assertEqual(rx.query_bigram("温度 温度"), '"温度"')

    def test_trigram_sliding_drops_short_pieces(self):
        self.assertEqual(rx.query_trigram_sliding("温度"), "")
        self.assertEqual(rx.query_trigram_sliding("学习率调度 lr"), '"学习率" OR "习率调" OR "率调度"')

    def test_control_characters_removed(self):
        self.assertEqual(rx.query_plain("ab\x00cd\x07 ef"), '"ab" OR "cd" OR "ef"')


HOSTILE = [
    "", "   ", '"', '""', '"""', "'", "a\"b", 'he said "hello world"', "AND", "OR", "NOT", "NEAR",
    "a AND b", "a OR", "NOT a", "NEAR(a b, 3)", "a NEAR/2 b", "(a", "a)", "((()))", "a*", "*", "^a", "a^2",
    "body:a", "body : a", "{body}:a", "-a", "a - b", "a+b", "+", "a:b:c", "col:", ":", ";", "\\", "\\\"",
    "a\\b", "%", "_", "a%b", "foo; DROP TABLE items;--", "' OR 1=1 --", "\x00", "a\x00b", "\t\n", "a\tb\nc",
    "1e-4", "v0.8", "C++", "c#", "--json", "tidepool/config.toml", "/scratch/<project>/ckpt", "STAGE=3",
    "蒸馏", "温度？", "“灯塔”", "学习率用1e-4配合cosine调度", "回放缓冲区的容量是多少？！", "，。、；：",
    "Kestrel-7731", "ember-teacher-ep120", "a" * 5000, "温" * 2000, "\U00020000\U00020001", "😀", "😀 emoji",
    "ａｂｃ", "é", "e\u0301", "\u200b", "a\u200bb", "\ufeffbom", "\ud7ff", "<b>tag</b>", "[x]", "{x}", "a|b",
    "a&b", "a!b", "~a", "`a`", "@a", "#a", "$a", "a=b", "a<b>c", "a,b", "a.b", "?", "!", "NEAR AND OR NOT",
]


class EscapingAgainstRealFts5Test(unittest.TestCase):
    """No hostile input may raise, for any query builder, against a real FTS5 table."""

    @classmethod
    def setUpClass(cls):
        cls.conn = sqlite3.connect(":memory:")
        corpus = [
            {"id": "d1", "scope": "global", "sensitivity": "normal", "valid": True, "superseded_by": None,
             "trust": 0.9, "created_at": "2026-01-01", "body": "蒸馏温度设为 4，用cosine调度。"},
            {"id": "d2", "scope": "global", "sensitivity": "normal", "valid": True, "superseded_by": None,
             "trust": 0.9, "created_at": "2026-01-01", "body": 'He said "hello world" AND NOT goodbye; a*b (c) body:x'},
        ]
        rx.create_items(cls.conn, corpus)
        for table in rx.INDEXES:
            rx.create_index(cls.conn, table, corpus)

    def _run(self, table, match):
        if not match:
            return []
        sql = "SELECT rowid FROM %s WHERE %s MATCH ?" % (table, table)
        return [r[0] for r in self.conn.execute(sql, (match,))]   # must not raise

    def test_hostile_inputs_never_raise(self):
        for text in HOSTILE:
            with self.subTest(text=text[:40]):
                self._run("fts_uni", rx.query_plain(text))
                self._run("fts_tri", rx.query_plain(text))
                self._run("fts_tri", rx.query_trigram_sliding(text))
                self._run("fts_big", rx.query_bigram(text))

    def test_fts_search_wrapper_reports_no_errors(self):
        before = len(rx.ERRORS)
        for text in HOSTILE:
            rx.fts_search(self.conn, "fts_big", rx.query_bigram(text), 10, allowed=["global"], valid_only=True)
        self.assertEqual(len(rx.ERRORS), before)

    def test_quoted_user_text_is_matched_literally(self):
        self.assertEqual(self._run("fts_uni", rx.query_plain('"hello')), [2])
        self.assertEqual(self._run("fts_uni", rx.query_plain("NOT")), [2])       # the word, not the operator
        self.assertEqual(self._run("fts_uni", rx.query_plain("body:hello")), [])  # phrase 'body hello' is absent

    def test_operator_words_do_not_act_as_operators(self):
        # as an operator, `hello NOT goodbye` would exclude d2; as quoted OR-ed terms it matches d2
        self.assertEqual(self._run("fts_uni", rx.query_plain("hello NOT goodbye")), [2])

    def test_bigram_index_finds_two_char_word_and_glued_english(self):
        self.assertEqual(self._run("fts_big", rx.query_bigram("温度")), [1])
        self.assertEqual(self._run("fts_big", rx.query_bigram("cosine")), [1])
        self.assertEqual(self._run("fts_uni", rx.query_plain("温度")), [])
        self.assertEqual(self._run("fts_uni", rx.query_plain("cosine")), [])
        self.assertEqual(self._run("fts_tri", rx.query_plain("温度")), [])
        self.assertEqual(self._run("fts_tri", rx.query_plain("cosine")), [1])


if __name__ == "__main__":
    unittest.main()
