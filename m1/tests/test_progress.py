"""D49: a progress card per project, written from the owner's own coding sessions.
Standard library only:  python3 -m unittest discover -s tests -v"""
import json
import os
import pathlib
import sys
import time
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import test_relay as tr  # noqa: E402
from relay import engine, gate, progress, worker  # noqa: E402

CARD = {"goal": "Ship the quiet flag", "done": ["parser written"], "decided": ["no config file"],
        "waiting": ["name of the flag?"], "next": ["write the tests"]}
FAKE_SECRET = "sk-" + "a1B2" * 8


def stamp(ts):
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(ts))


def line(who, text, ts, **extra):
    content = text if who == "user" else [{"type": "text", "text": text}]
    return json.dumps(dict({"type": who, "timestamp": stamp(ts), "message": {"role": who, "content": content}}, **extra))


class CardTests(tr.Base):
    def put(self, card=CARD, project="sidecar", who="worker"):
        return gate.handle(who, self.cfg_path, "card --project %s --source claude-code" % project, json.dumps(card))

    def test_the_assistant_reads_a_card_the_worker_wrote(self):
        self.assertTrue(self.put()["ok"])
        got = self.muse("progress sidecar")
        self.assertTrue(got["ok"], got)
        self.assertEqual(got["card_quoted"]["next"], ["write the tests"])
        self.assertIn("when", got)

    def test_only_a_worker_writes_and_only_what_the_assistant_may_see_is_read(self):
        self.assertFalse(self.put(who="muse")["ok"])
        self.assertTrue(self.put(project="homeledger")["ok"])
        self.assertFalse(self.muse("progress homeledger")["ok"])
        self.assertNotIn("homeledger", json.dumps(self.muse("digest")))

    def test_a_malformed_card_is_refused_and_a_long_one_is_cut(self):
        for bad in ([], {"goal": ""}, {"goal": "x", "done": "text"}, {"goal": 3}):
            self.assertFalse(self.put(bad)["ok"], bad)
        self.put(dict(CARD, goal="g" * 1000, done=["d" * 1000] * 10, extra="dropped"))
        card = self.muse("progress sidecar")["card_quoted"]
        self.assertLess(len(json.dumps(card)), 8000)
        self.assertNotIn("extra", card)

    def test_the_card_goes_into_the_next_brief_and_the_digest(self):
        self.put()
        tid = self.muse("submit --project sidecar --text 'carry on with the next step'")["task_id"]
        ctx = engine.Ctx(self.cfg_path)
        brief = engine.brief(ctx, engine._task(ctx, tid))
        self.assertEqual(brief["progress_quoted"]["goal"], CARD["goal"])
        self.assertEqual(self.muse("digest")["progress"][0]["project"], "sidecar")

    def test_progress_lists_what_relay_finished_after_the_card(self):
        self.put()
        self.set_default("sidecar", "fake")
        self.muse("submit --project sidecar --text 'do it'")
        engine.tick(engine.Ctx(self.cfg_path))
        self.assertEqual(len(self.muse("progress sidecar")["since_card"]), 1)

    def test_a_project_without_a_card_says_so(self):
        got = self.muse("progress sidecar")
        self.assertTrue(got["ok"])
        self.assertIsNone(got["card_quoted"])

    def test_the_card_text_stays_out_of_the_event_log(self):
        self.put()
        rows = engine.Ctx(self.cfg_path).conn.execute("SELECT data FROM events").fetchall()
        self.assertNotIn("quiet flag", " ".join(r["data"] for r in rows))


class ReadTests(tr.Base):
    def setUp(self):
        super().setUp()
        self.now = time.time()
        self.dir = pathlib.Path(self.tmp) / "sessions"
        self.dir.mkdir()

    def write(self, *lines, name="a.jsonl", age=3600):
        p = self.dir / name
        p.write_text("\n".join(lines) + "\n", encoding="utf8")
        os.utime(p, (self.now - age, self.now - age))

    def test_only_what_was_said_in_the_main_thread_is_read(self):
        t = self.now - 4000
        self.write(line("user", "add a flag", t), line("assistant", "added it", t + 1),
                   line("user", "META", t, isMeta=True), line("assistant", "SIDE", t, isSidechain=True),
                   json.dumps({"type": "user", "timestamp": stamp(t), "message": {"content": [
                       {"type": "tool_result", "content": "TOOL OUTPUT"}]}}),
                   json.dumps({"type": "assistant", "timestamp": stamp(t), "message": {"content": [
                       {"type": "thinking", "thinking": "THOUGHT"}, {"type": "tool_use", "input": {"x": "INPUT"}}]}}),
                   line("user", "hi <system-reminder>REMINDER</system-reminder> there", t + 2), "not json")
        text, newest = progress.gather(self.dir, 0, self.now)
        self.assertIn("add a flag", text)
        self.assertIn("added it", text)
        for hidden in ("META", "SIDE", "TOOL OUTPUT", "THOUGHT", "INPUT", "REMINDER"):
            self.assertNotIn(hidden, text)
        self.assertAlmostEqual(newest, t + 2, delta=2)

    def test_only_what_is_new_is_read_and_the_newest_survives_the_cut(self):
        t = self.now - 5000
        self.write(line("user", "OLD", t), line("user", "x" * 2000, t + 50), line("user", "NEWEST", t + 100))
        self.assertNotIn("OLD", progress.gather(self.dir, t + 10, self.now)[0])
        self.assertIn("NEWEST", progress.gather(self.dir, 0, self.now, cap=300)[0])
        self.assertLessEqual(len(progress.gather(self.dir, 0, self.now, cap=300)[0]), 300)

    def test_a_password_inside_an_address_is_blanked(self):
        got = progress.redact("use postgresql://postgres.ab:" + "Xy7pass!word" + "@db.example.com:5432/x and https://a.com/b:c")
        self.assertNotIn("Xy7pass", got)
        self.assertIn("https://a.com/b:c", got)

    def test_secrets_are_blanked(self):
        for text, secret in (("key " + FAKE_SECRET, FAKE_SECRET), ("password: hunter22x", "hunter22x"),
                             ("密码是 hunter22x", "hunter22x"), ("mail a.b@example.com", "a.b@example.com"),
                             ("card 4111 1111 1111 1111 ok", "4111"), ("ssn 123-45-6789", "123-45-6789"),
                             ("host 10.1.2.3", "10.1.2.3"), ("see /Users/someone/x", "someone")):
            self.assertNotIn(secret, progress.redact(text), text)
        self.assertEqual(progress.redact("commit 360f052, 291 tests, 2026-12-23"), "commit 360f052, 291 tests, 2026-12-23")


class UpdateTests(ReadTests):
    """progress.update: one start of the worker writes at most one card, and only for a project that opted in."""

    def setUp(self):
        super().setUp()
        self.sent = []
        self.state = pathlib.Path(self.tmp) / "wstate"
        self.state.mkdir()
        self.brief = pathlib.Path(self.tmp) / "seen.txt"

    def cfg(self, reply=json.dumps(CARD), on=True):
        prog = "import sys,json; open(%r,'w').write(sys.stdin.read()); print(json.dumps({'result': %r}))" % (
            str(self.brief), reply)
        return {"state_dir": str(self.state), "projects": {"sidecar": {"repo": "/x", "progress": on},
                                                          "kvlab": {"repo": "/y"}},
                "progress": {"argv": [tr.PY, "-c", prog], "timeout_seconds": 20}}

    def call(self, args, stdin=""):
        self.sent.append((args, stdin))
        return {"ok": True}

    def run_it(self, cfg=None, now=None, allow=lambda: True):
        return progress.update(cfg or self.cfg(), self.call, now or self.now, lambda repo: self.dir, allow)

    def test_a_quiet_session_becomes_a_card_once(self):
        self.write(line("user", "add a flag " + FAKE_SECRET, self.now - 3700))
        self.assertEqual(self.run_it()["did"], "card")
        self.assertEqual(self.sent[0][0][:3], ["card", "--project", "sidecar"])
        self.assertEqual(json.loads(self.sent[0][1])["goal"], CARD["goal"])
        self.assertNotIn(FAKE_SECRET, self.brief.read_text())
        self.assertIsNone(self.run_it(now=self.now + 9000))
        self.assertEqual(len(self.sent), 1)

    def test_a_project_that_did_not_opt_in_is_never_read(self):
        self.write(line("user", "add a flag", self.now - 3700))
        self.assertIsNone(progress.update(self.cfg(on=False), self.call, self.now, lambda repo: self.fail("read"),
                                          lambda: True))

    def test_a_session_still_in_use_waits_but_not_for_ever(self):
        self.write(line("user", "typing", self.now - 30), age=30)
        self.assertIsNone(self.run_it())
        (self.state / "progress.json").write_text(json.dumps({"sidecar": {"at": self.now - 5 * 3600, "seen": 0}}))
        self.assertEqual(self.run_it()["did"], "card")

    def test_a_bad_answer_sends_nothing_and_does_not_retry_at_once(self):
        self.write(line("user", "add a flag", self.now - 3700))
        self.assertEqual(self.run_it(self.cfg("I cannot do that"))["did"], "card-failed")
        self.assertEqual(self.sent, [])
        self.assertIsNone(self.run_it(now=self.now + 60))
        self.assertEqual(self.run_it(now=self.now + 7200)["did"], "card")

    def test_the_daily_limit_stops_it(self):
        self.write(line("user", "add a flag", self.now - 3700))
        self.assertIsNone(self.run_it(allow=lambda: False))
        self.assertEqual(self.sent, [])

    def test_cards_have_their_own_daily_limit_and_the_longest_waiting_project_goes_first(self):
        self.write(line("user", "add a flag", self.now - 3700))
        cfg = self.cfg()
        cfg["projects"]["kvlab"]["progress"] = True
        cfg["progress"]["max_per_day"] = 2
        (self.state / "progress.json").write_text(json.dumps({"kvlab": {"at": self.now - 90000},
                                                              "sidecar": {"at": self.now - 99000}}))
        self.assertEqual(self.run_it(cfg)["project"], "sidecar")
        self.assertEqual(self.run_it(cfg)["project"], "kvlab")
        self.write(line("user", "more", self.now + 7000), age=-7000)
        self.assertIsNone(self.run_it(cfg, now=self.now + 9000))
        self.assertEqual(self.run_it(cfg, now=self.now + 90000)["did"], "card")

    def test_sessions_in_the_projects_worktrees_count(self):
        tree = self.dir.parent / (self.dir.name + "--claude-worktrees-x")
        tree.mkdir()
        self.addCleanup(__import__("shutil").rmtree, str(tree))
        (tree / "a.jsonl").write_text(line("user", "said in a worktree", self.now - 3700) + "\n")
        self.assertIn("said in a worktree", progress.gather(self.dir, 0, self.now)[0])

    def test_what_matches_the_work_patterns_is_neither_read_nor_kept(self):
        self.write(line("user", "add a flag", self.now - 3700), line("user", "ACME ranking plan", self.now - 3600))
        cfg = self.cfg(json.dumps(dict(CARD, done=["parser written", "acme review"])))
        cfg["progress"]["work_patterns"] = ["acme"]
        self.assertEqual(self.run_it(cfg)["did"], "card")
        self.assertNotIn("ACME", self.brief.read_text())
        self.assertEqual(json.loads(self.sent[0][1])["done"], ["parser written"])

    def test_the_previous_card_is_given_and_a_secret_in_the_answer_is_blanked(self):
        self.write(line("user", "add a flag", self.now - 3700))
        self.run_it(self.cfg(json.dumps(dict(CARD, done=["used " + FAKE_SECRET]))))
        self.assertNotIn(FAKE_SECRET, self.sent[0][1])
        self.write(line("user", "more", self.now + 5000), age=-5000)
        self.run_it(now=self.now + 9000)
        self.assertIn("no config file", self.brief.read_text())

    def test_the_scheduled_worker_writes_a_card_only_when_it_has_no_task(self):
        self.write(line("user", "add a flag", self.now - 3700))
        cfg = dict(self.cfg(), max_runs_per_day=1, executors={"claude": {"argv": ["x"]}})
        cfg["progress"]["sessions_dir"] = {"sidecar": str(self.dir)}

        def call(args, stdin=""):
            return {"ok": True, "brief": None} if args[0] == "worker-next" else self.call(args, stdin)
        self.assertEqual(worker.run_guarded(cfg, call)["did"], "card")
        (self.state / "progress.json").unlink()
        self.assertEqual(worker.run_guarded(cfg, call)["did"], "capped")


if __name__ == "__main__":
    unittest.main()
