"""The assistant says what kind of task it is (change, question, research) and the kind picks the executor.
Standard library only:  python3 -m unittest discover -s tests -v"""
import contextlib
import io
import json
import pathlib
import sqlite3
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import test_relay as tr  # noqa: E402
from relay import cli, engine, memory, store  # noqa: E402

# The tasks table as it was before the kind column existed.
OLD_TASKS = """
CREATE TABLE tasks (
  id TEXT PRIMARY KEY, submission_id TEXT NOT NULL, principal TEXT NOT NULL, text TEXT NOT NULL,
  project TEXT, basis TEXT, executor TEXT, tier TEXT, state TEXT NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 0, lease_id TEXT, lease_until REAL, session_ref TEXT,
  result_label TEXT, result_summary TEXT, rules_applied TEXT NOT NULL DEFAULT '[]',
  created_at REAL NOT NULL, updated_at REAL NOT NULL);
"""


class KindBase(tr.Base):
    def setUp(self):
        super().setUp()
        self.configure(lambda cfg: cfg.update(kind_executors={"change": "codex", "question": "claude"}))

    def configure(self, change):
        cfg = json.loads(pathlib.Path(self.cfg_path).read_text(encoding="utf8"))
        change(cfg)
        pathlib.Path(self.cfg_path).write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf8")
        self.ctx = engine.Ctx(self.cfg_path)

    def chosen(self, tid):
        """The note of the event that put the task in its current place after triage."""
        rows = engine.Ctx(self.cfg_path).conn.execute(
            "SELECT data FROM events WHERE task_id=? AND kind='state' ORDER BY seq", (tid,)).fetchall()
        return [json.loads(r["data"]) for r in rows if "executor_chosen_by" in json.loads(r["data"])][-1]

    def owner_cli(self, *args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cli.main(["--config", self.cfg_path] + list(args))
        return code, json.loads(buf.getvalue())


class KindRoutingTests(KindBase):
    def test_change_and_question_go_to_the_executors_the_config_names(self):
        a = self.muse('submit --text "sidecar: 修改 README，去掉旧的安装段落" --kind change')
        b = self.muse('submit --text "sidecar: what does the parser do with empty lines" --kind question')
        self.assertEqual((a["ok"], a["executor"], a["kind"]), (True, "codex", "change"))
        self.assertEqual((b["executor"], b["kind"]), ("claude", "question"))
        self.assertEqual(self.chosen(a["task_id"])["executor_chosen_by"], "kind")
        self.assertEqual(self.task(a["task_id"])["kind"], "change")

    def test_a_projects_own_mapping_comes_before_the_top_level_one(self):
        self.configure(lambda cfg: cfg["projects"]["sidecar"].update(kind_executors={"question": "fake"}))
        a = self.muse('submit --text "sidecar: what does it do" --kind question')
        b = self.muse('submit --text "sidecar: rename the flag" --kind change')     # not in the project's mapping
        c = self.muse('submit --text "paperdraft: what is section 2 about" --kind question')
        self.assertEqual((a["executor"], b["executor"], c["executor"]), ("fake", "codex", "claude"))

    def test_an_owner_rule_still_wins_over_the_kind(self):
        c = self.ctx.conn
        mid = memory.propose(c, self.ctx.vault, "rule", "project:sidecar", "parser work goes to fake",
                             "parser 相关的都交给 fake。", source="owner", keywords=["parser"],
                             effect={"executor": "fake"})
        memory.set_status(c, self.ctx.vault, mid, "active", "owner")
        a = self.muse('submit --text "sidecar: change the parser" --kind change')
        self.assertEqual(a["executor"], "fake")
        self.assertEqual(self.chosen(a["task_id"])["executor_chosen_by"], "rule")

    def test_the_kind_wins_over_keyword_routes(self):
        plain = self.muse('submit --text "sidecar: research how other tools name this flag"')
        kinded = self.muse('submit --text "sidecar: research how other tools name this flag, then rename ours" '
                           '--kind change')
        self.assertEqual((plain["executor"], plain["kind"]), ("chatgpt", None))   # unchanged without a kind
        self.assertEqual(kinded["executor"], "codex")

    def test_a_kind_with_no_executor_falls_back_and_the_task_says_so(self):
        a = self.muse('submit --text "sidecar: research flag naming in other tools" --kind research')
        b = self.muse('submit --text "sidecar: compare two parsers" --kind research')
        self.assertEqual((a["executor"], a["kind"]), ("chatgpt", "research"))       # keyword route
        self.assertEqual(b["executor"], "claude")                                    # project default
        note = self.chosen(a["task_id"])
        self.assertEqual(note["executor_chosen_by"], "keyword")
        self.assertIn("no executor is configured for kind research", note["kind_note"])
        self.assertIn("kind_note", self.chosen(b["task_id"]))
        self.assertNotIn("kind_note", self.chosen(self.muse('submit --text "sidecar: x" --kind change')["task_id"]))

    def test_the_tier_rules_still_apply_to_an_executor_chosen_by_kind(self):
        self.configure(lambda cfg: cfg["kind_executors"].update(change="publish"))
        a = self.muse('submit --text "sidecar: rename the flag" --kind change')
        self.assertEqual((a["state"], a["executor"]), ("waiting_decision", "publish"))

    def test_an_unknown_kind_is_refused_and_nothing_is_filed(self):
        r = self.muse('submit --text "sidecar: deploy it" --kind deploy')
        self.assertFalse(r["ok"])
        self.assertEqual(r["error"], "kind must be one of: change, question, research")
        code, out = self.owner_cli("submit", "--text", "sidecar: deploy it", "--kind", "deploy")
        self.assertEqual((code, out["ok"]), (1, False))
        self.assertEqual(self.ctx.conn.execute("SELECT COUNT(*) c FROM tasks").fetchone()["c"], 0)

    def test_a_config_mapping_that_names_no_such_executor_or_kind_is_refused(self):
        for bad in ({"change": "nobody"}, {"chat": "claude"}, ["claude"]):
            cfg = json.loads(pathlib.Path(self.cfg_path).read_text(encoding="utf8"))
            cfg["kind_executors"] = bad
            self.assertTrue(engine.validate(cfg), bad)
            cfg = json.loads(pathlib.Path(self.cfg_path).read_text(encoding="utf8"))
            cfg["projects"]["sidecar"]["kind_executors"] = bad
            self.assertTrue(engine.validate(cfg), bad)

    def test_the_owner_cli_accepts_a_kind(self):
        code, out = self.owner_cli("submit", "--text", "sidecar: 修改 README", "--kind", "change")
        self.assertEqual((code, out["executor"], out["kind"]), (0, "codex", "change"))

    def test_a_clarified_task_keeps_its_kind(self):
        r = self.muse('submit --text "把上周那个想法改一下" --kind change')
        self.assertEqual(r["state"], "needs_clarify")
        q = self.muse("digest")["waiting_on_you"][0]
        a = self.muse("answer %s sidecar" % q["question_id"])
        self.assertEqual((a["executor"], a["kind"]), ("codex", "change"))

    def test_status_digest_and_the_brief_show_the_kind(self):
        self.configure(lambda cfg: cfg["kind_executors"].update(question="fake"))
        a = self.muse('submit --text "sidecar: what does it do" --kind question')
        b = self.muse('submit --text "sidecar: rename the flag" --kind change')
        engine.tick(engine.Ctx(self.cfg_path))
        self.assertEqual(self.muse("status " + a["task_id"])["kind"], "question")
        d = self.muse("digest")
        self.assertEqual([x["kind"] for x in d["done"]], ["question"])
        self.assertEqual([x["kind"] for x in d["not_done"]], ["change"])
        brief = tr.gate.handle("worker", self.cfg_path, "worker-next --executors codex")["brief"]
        self.assertEqual((brief["task_id"], brief["kind"]), (b["task_id"], "change"))

    def test_the_same_external_id_is_still_one_task_whatever_the_kind(self):
        a = self.muse('submit --text "sidecar: rename the flag" --external-id k1 --kind change')
        b = self.muse('submit --text "sidecar: rename the flag" --external-id k1 --kind question')
        c = self.muse('submit --text "sidecar: rename the flag" --external-id k1')
        self.assertEqual({a["task_id"], b["task_id"], c["task_id"]}, {a["task_id"]})
        self.assertTrue(b["duplicate"] and c["duplicate"])
        self.assertEqual((b["kind"], b["executor"]), ("change", "codex"))


class MigrationTests(tr.Base):
    def test_a_ledger_from_before_the_kind_column_is_migrated_in_place_and_keeps_its_rows(self):
        db = pathlib.Path(self.tmp) / "old" / "relay.db"
        db.parent.mkdir()
        old = sqlite3.connect(str(db))
        old.executescript(OLD_TASKS)
        old.execute("INSERT INTO tasks(id, submission_id, principal, text, project, executor, state, result_label, "
                    "result_summary, created_at, updated_at) VALUES ('t-old1', 's-old1', 'muse', 'sidecar: old', "
                    "'sidecar', 'claude', 'done', 'reported', 'an old answer', ?, ?)",
                    (store.now(), store.now()))
        old.commit()
        old.close()
        cfg = json.loads(pathlib.Path(self.cfg_path).read_text(encoding="utf8"))
        cfg["db"] = str(db)
        pathlib.Path(self.cfg_path).write_text(json.dumps(cfg), encoding="utf8")
        ctx = engine.Ctx(self.cfg_path)
        cols = [r["name"] for r in ctx.conn.execute("PRAGMA table_info(tasks)")]
        self.assertIn("kind", cols)
        self.assertEqual(cols.count("kind"), 1)
        st = engine.status(ctx, "muse", "t-old1")
        self.assertEqual((st["summary_quoted"], st["kind"], st["label"]), ("an old answer", None, "reported"))
        self.assertEqual(engine.digest(ctx, "muse")["done"][0]["task_id"], "t-old1")
        store.connect(str(db)).close()   # a second start changes nothing and does not fail
        engine.Ctx(self.cfg_path)
        r = self.muse('submit --text "sidecar: rename the flag" --kind question')
        self.assertEqual((r["ok"], r["kind"]), (True, "question"))
        self.assertEqual(self.task("t-old1")["text"], "sidecar: old")


class KindRequiredTests(KindBase):
    """A principal with must_state_kind: "go on with it" said without a kind used to end at the read-only default."""

    def setUp(self):
        super().setUp()
        self.configure(lambda cfg: cfg["principals"]["muse"].update(must_state_kind=True))

    def count(self):
        return self.ctx.conn.execute("SELECT COUNT(*) c FROM tasks").fetchone()["c"]

    def test_a_task_only_the_default_would_catch_is_sent_back_and_not_filed(self):
        r = self.muse('submit --text "sidecar: 继续做下一步吧" --external-id k1')
        self.assertFalse(r["ok"])
        for part in ("not filed", "--kind", "change", "question", "research"):
            self.assertIn(part, r["error"])
        self.assertEqual(self.count(), 0)
        again = self.muse('submit --text "sidecar: 继续做下一步吧" --external-id k1 --kind change')
        self.assertEqual((again["ok"], again["duplicate"], again["executor"]), (True, False, "codex"))

    def test_words_that_name_an_executor_need_no_kind(self):
        self.configure(lambda cfg: cfg.update(routes=[{"when_any": ["发布"], "executor": "fake"}]))
        r = self.muse('submit --text "sidecar: 发布新版本"')
        self.assertEqual((r["ok"], r["executor"]), (True, "fake"))

    def test_a_repeat_delivery_and_a_redo_are_not_asked_again(self):
        self.configure(lambda cfg: cfg["principals"]["muse"].pop("must_state_kind"))
        first = self.muse('submit --text "sidecar: 继续" --external-id k2')
        self.configure(lambda cfg: cfg["principals"]["muse"].update(must_state_kind=True))
        again = self.muse('submit --text "sidecar: 继续" --external-id k2')
        self.assertEqual((again["ok"], again["task_id"]), (True, first["task_id"]))
        redo = engine.submit(self.ctx, "muse", "再来", "sidecar", "redo:x:0", None, redo_of=first["task_id"])
        self.assertTrue(redo["filed"])

    def test_the_owner_is_not_asked(self):
        self.assertTrue(engine.submit(self.ctx, "owner", "sidecar: 继续做")["filed"])

    def test_the_setting_must_be_true_or_false(self):
        cfg = json.loads(pathlib.Path(self.cfg_path).read_text(encoding="utf8"))
        cfg["principals"]["muse"]["must_state_kind"] = "yes"
        self.assertTrue(any("must_state_kind" in p for p in engine.validate(cfg)))


if __name__ == "__main__":
    unittest.main()
