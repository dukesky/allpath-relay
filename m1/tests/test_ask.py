"""D50: an executor that needs a choice from the owner stops, asks with options and background, and goes on after
the answer. Standard library only:  python3 -m unittest discover -s tests -v"""
import json
import pathlib
import subprocess
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import test_relay as tr  # noqa: E402
from relay import ask, engine, gate, review, store, worker  # noqa: E402

Q = {"question": "Which name for the flag?", "options": [{"name": "--quiet", "means": "common, clashes with -q"},
                                                         {"name": "--silent", "means": "no clash"}],
     "recommend": "--silent", "why": "nothing else uses it", "context": "two scripts already pass -q"}


def answer_with(q=Q, before="I read the parser."):
    return before + "\n" + ask.MARK + "\n" + json.dumps(q, ensure_ascii=False)


class ExtractTests(unittest.TestCase):
    def test_a_question_is_taken_off_the_end_of_the_answer(self):
        text, q = ask.extract(answer_with())
        self.assertEqual(text, "I read the parser.")
        self.assertEqual(q["recommend"], "--silent")
        fenced = "Done so far.\n" + ask.MARK + "\n```json\n" + json.dumps(Q, indent=1) + "\n```"
        self.assertEqual(ask.extract(fenced)[1]["question"], Q["question"])

    def test_anything_else_stays_an_ordinary_answer(self):
        one = dict(Q, options=Q["options"][:1])
        twice = dict(Q, options=[Q["options"][0]] * 2)
        for text in ("plain", ask.MARK + "\nnot json", answer_with(one), answer_with(twice),
                     answer_with(dict(Q, question="")), answer_with(dict(Q, options="ab"))):
            self.assertEqual(ask.extract(text), (text, None))

    def test_a_recommendation_that_is_not_an_option_is_dropped(self):
        self.assertEqual(ask.extract(answer_with(dict(Q, recommend="--hush")))[1]["recommend"], "")


class AskTests(tr.Base):
    def setUp(self):
        super().setUp()
        cfg = json.loads(pathlib.Path(self.cfg_path).read_text(encoding="utf8"))
        cfg["principals"]["muse"].update(copy_results=True, relay_owner_decisions={"max_tier": "R2"})
        pathlib.Path(self.cfg_path).write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf8")
        self.tid = self.muse("submit --project sidecar --text 'add a flag that hides output'")["task_id"]

    def w(self, line, stdin=""):
        return gate.handle("worker", self.cfg_path, line, stdin)

    def lease(self):
        return self.w("worker-next --executors claude")["brief"]

    def ask(self, q=Q):
        b = self.lease()
        return self.w("worker-report --task %s --lease %s --status ask" % (self.tid, b["lease_id"]),
                      json.dumps({"summary": "I read the parser.", "decision": q}))

    def test_the_assistant_gets_the_question_with_its_background_and_the_work_goes_on(self):
        self.assertTrue(self.lease_flag())
        self.assertTrue(self.ask()["ok"])
        self.assertEqual(self.task(self.tid)["state"], "waiting_decision")
        self.assertIsNone(self.lease())
        got = self.muse("inbox")
        m = [m for m in got["messages"] if m["kind"] == "question"][0]
        self.assertEqual(m["decision_quoted"]["context"], Q["context"])
        self.assertEqual(m["options"], ["--quiet", "--silent", "other"])
        w = self.muse("digest")["waiting_on_you"][0]
        self.assertEqual(w["decision_quoted"]["recommend"], "--silent")
        self.assertTrue(self.muse("answer %s -- --silent --owner-words x" % m["question_id"])["ok"] is False)
        self.assertFalse(self.muse("answer %s 2" % m["question_id"])["ok"])  # not without his words
        self.assertTrue(self.muse("answer %s 2 --owner-words '用第二个，短一点'" % m["question_id"])["ok"])
        b = self.lease()
        self.assertEqual(b["decisions"][0]["answer"], "--silent")
        self.assertEqual(b["decisions"][0]["owner_words"], "用第二个，短一点")
        self.assertIn("I read the parser", b["before_asking_quoted"])

    def lease_flag(self):
        """may_ask is offered; looked at through a brief, without using up the lease."""
        ctx = engine.Ctx(self.cfg_path)
        return engine.brief(ctx, engine._task(ctx, self.tid)).get("may_ask")

    def qid(self):
        return self.ctx.conn.execute("SELECT id FROM questions WHERE state='open'").fetchone()["id"]

    def test_his_own_answer_is_taken_when_no_option_fits(self):
        self.ask()
        ctx = engine.Ctx(self.cfg_path)
        with self.assertRaises(engine.Refused):
            engine.answer(ctx, "owner", self.qid(), "other")
        engine.answer(ctx, "owner", self.qid(), "other", "call it --hush")
        self.assertEqual(self.lease()["decisions"][0]["owner_words"], "call it --hush")

    def test_an_answer_grants_nothing(self):
        self.ask()
        before = self.task(self.tid)["tier"]
        engine.answer(engine.Ctx(self.cfg_path), "owner", self.qid(), "--quiet")
        self.assertEqual(self.task(self.tid)["tier"], before)
        self.assertEqual(self.task(self.tid)["state"], "ready")

    def test_a_question_he_answered_elsewhere_is_not_put_to_him_again(self):
        self.ask()
        engine.answer(engine.Ctx(self.cfg_path), "owner", self.qid(), "--quiet")
        self.assertEqual(self.muse("inbox")["messages"], [])

    def test_it_can_ask_twice_and_no_more(self):
        for _ in range(2):
            self.assertTrue(self.ask()["ok"])
            engine.answer(engine.Ctx(self.cfg_path), "owner", self.qid(), "--quiet")
        self.assertFalse(self.lease_flag())
        self.assertFalse(self.ask()["ok"])

    def test_a_malformed_question_is_refused(self):
        self.assertFalse(self.ask(dict(Q, options=[]))["ok"])
        self.assertEqual(self.task(self.tid)["state"], "leased")

    def test_the_question_stays_out_of_the_event_log(self):
        self.ask()
        rows = self.ctx.conn.execute("SELECT data FROM events").fetchall()
        self.assertNotIn("Which name", " ".join(r["data"] for r in rows))

    def test_the_reviewer_sees_what_he_chose(self):
        self.ask()
        engine.answer(engine.Ctx(self.cfg_path), "owner", self.qid(), "--silent")
        self.assertIn("--silent", review._request(self.lease()))

    def test_a_redo_keeps_what_he_chose(self):
        self.ask()
        engine.answer(engine.Ctx(self.cfg_path), "owner", self.qid(), "--silent")
        b = self.lease()
        self.w("worker-report --task %s --lease %s --status done" % (self.tid, b["lease_id"]), "did it")
        self.muse("feedback %s redo --owner-words 'shorter help text'" % self.tid)
        self.assertEqual(self.lease()["decisions"][0]["answer"], "--silent")


class OldLedgerTests(tr.Base):
    def test_a_ledger_from_before_gets_the_new_columns(self):
        path = str(pathlib.Path(self.tmp) / "old.db")
        conn = store.connect(path)
        conn.execute("DROP TABLE questions")
        conn.execute("CREATE TABLE questions (id TEXT PRIMARY KEY, task_id TEXT, kind TEXT, text TEXT, options TEXT, "
                     "state TEXT DEFAULT 'open', answer TEXT, answered_by TEXT, created_at REAL, answered_at REAL)")
        conn.close()
        have = {r["name"] for r in store.connect(path).execute("PRAGMA table_info(questions)")}
        self.assertTrue({"detail", "words"} <= have)


class WorkerTests(tr.Base):
    def go(self, ex, brief, repo=None):
        sent = []
        b = dict({"task_id": "t-0a1b2c3d", "executor": "claude", "lease_id": "l", "project": "p", "owner_words": "x"},
                 **brief)

        def call(args, stdin=""):
            if args[0] == "worker-next":
                return {"ok": True, "brief": b}
            sent.append((args, stdin))
            return {"ok": True}
        cfg = {"name": "w", "executors": {"claude": ex}, "projects": {"p": {"repo": repo}} if repo else {}}
        out = worker.run_once(cfg, call, pathlib.Path(self.tmp) / "run")
        return out, sent

    def argv(self, also=""):
        return [tr.PY, "-c", "import json; %s; print(json.dumps({'result': %r}))" % (also or "pass", answer_with())]

    def test_a_question_is_reported_as_one_and_not_reviewed(self):
        out, sent = self.go({"argv": self.argv(), "review_by": "nobody"}, {"may_ask": True})
        self.assertEqual(sent[0][0][sent[0][0].index("--status") + 1], "ask")
        self.assertNotIn("--verdict", sent[0][0])
        self.assertEqual(json.loads(sent[0][1])["decision"]["question"], Q["question"])

    def test_without_leave_to_ask_it_is_an_ordinary_answer(self):
        self.assertIn("done", self.go({"argv": self.argv()}, {})[1][0][0])

    def test_a_write_task_that_asks_leaves_no_branch(self):
        repo = pathlib.Path(self.tmp) / "repo"
        repo.mkdir()
        git = lambda *a: subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t"]  # noqa
                                        + list(a), check=True, capture_output=True, text=True).stdout
        git("init", "-q")
        (repo / "a.txt").write_text("one\n")
        git("add", "."), git("commit", "-qm", "x")
        ex = {"mode": "write", "argv": ["x"], "argv_in_tree": self.argv("open('a.txt','a').write('two')")}
        out, sent = self.go(ex, {"may_ask": True}, str(repo))
        self.assertIn("ask", sent[0][0])
        self.assertNotIn("relay/", git("branch", "-a"))


if __name__ == "__main__":
    unittest.main()
