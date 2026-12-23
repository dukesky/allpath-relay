"""D48: the owner accepts a result, or says what is wrong and the next round starts by itself.
Standard library only:  python3 -m unittest discover -s tests -v"""
import json
import pathlib
import sqlite3
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import test_relay as tr  # noqa: E402
import test_workspace as tw  # noqa: E402
from relay import confine, engine, gate, memory, review, store, worker  # noqa: E402


class FeedbackBase(tw.WriteBase):
    def setUp(self):
        super().setUp()
        self.edit(lambda c: c["principals"]["muse"].update(copy_results=True, relay_owner_decisions={"max_tier": "R2"}))

    def edit(self, change):
        p = pathlib.Path(self.cfg_path)
        cfg = json.loads(p.read_text(encoding="utf8"))
        change(cfg)
        p.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf8")
        self.ctx = engine.Ctx(self.cfg_path)

    def finished(self, text="sidecar: add a --quiet flag", ok=True, principal="owner", **kw):
        t = engine.submit(self.ctx, principal, text, **kw)
        engine.complete(self.ctx, t["task_id"], ok, "added it in cli.py", "test")
        return t["task_id"]

    def say(self, tid, verdict, words="再短一点"):
        return self.muse("feedback %s %s --owner-words '%s'" % (tid, verdict, words))

    def events(self, kind):
        return [(r["task_id"], r["actor"], json.loads(r["data"])) for r in self.ctx.conn.execute(
            "SELECT * FROM events WHERE kind=? ORDER BY seq", (kind,))]


class AcceptTests(FeedbackBase):
    def test_accept_is_recorded_with_the_owners_words_and_starts_nothing(self):
        tid = self.finished()
        r = self.say(tid, "accept", "可以")
        self.assertEqual((r["ok"], r["verdict"]), (True, "accepted"))
        self.assertEqual(self.task(tid)["verdict"], "accepted")
        self.assertEqual(self.events("feedback"), [(tid, "muse", {"verdict": "accepted", "owner_words": "可以",
                                                                  "relayed_by": "muse"})])
        self.assertEqual(self.ctx.conn.execute("SELECT COUNT(*) c FROM tasks").fetchone()["c"], 1)
        self.assertEqual(self.muse("digest")["done"][0]["owner_verdict"], "accepted")

    def test_saying_accept_twice_is_recorded_once(self):
        tid = self.finished()
        self.say(tid, "accept"), self.say(tid, "accept")
        self.assertEqual(len(self.events("feedback")), 1)

    def test_only_a_finished_task_can_be_accepted(self):
        open_task = engine.submit(self.ctx, "owner", "sidecar: x")["task_id"]
        for tid in (open_task, self.finished(ok=False)):
            self.assertFalse(self.say(tid, "accept")["ok"])


class RedoTests(FeedbackBase):
    def test_redo_files_a_linked_task_on_the_same_project_executor_and_kind(self):
        tid = self.finished(kind="question")
        r = self.say(tid, "redo", "不对，改成默认开启")
        self.assertTrue(r["ok"], r)
        old, new = self.task(tid), self.task(r["task_id"])
        self.assertEqual(old["verdict"], "redo")
        self.assertEqual((new["redo_of"], new["text"], new["state"]), (tid, "不对，改成默认开启", "ready"))
        self.assertEqual([new[k] for k in ("project", "executor", "kind")],
                         [old[k] for k in ("project", "executor", "kind")])
        self.assertTrue(store.verify_chain(self.ctx.conn)[0])

    def test_the_brief_carries_the_first_request_every_remark_and_the_last_result(self):
        a = self.finished()
        b = self.say(a, "redo", "first remark")["task_id"]
        engine.complete(self.ctx, b, True, "second attempt", "test")
        c = self.say(b, "redo", "second remark")["task_id"]
        brief = engine.brief(self.ctx, self.task(c))
        self.assertEqual(brief["owner_words"], "second remark")
        self.assertEqual(brief["redo"], {
            "first_request": "sidecar: add a --quiet flag", "earlier_remarks": ["first remark"],
            "last_result_quoted": "second attempt", "earlier_tasks": [b, a]})
        self.assertIn("redo", brief["instructions"])
        self.assertNotIn("redo", engine.brief(self.ctx, self.task(a)))

    def test_a_long_spoken_remark_fits_but_not_without_limit(self):
        tid = self.finished()
        self.assertFalse(self.say(tid, "redo", "长" * 2001)["ok"])
        self.assertTrue(self.say(tid, "redo", "长" * 2000)["ok"])

    def test_a_failed_task_can_be_redone(self):
        self.assertTrue(self.say(self.finished(ok=False), "redo")["ok"])

    def test_repeating_the_same_words_does_not_start_a_second_round(self):
        tid = self.finished()
        a, b = self.say(tid, "redo"), self.say(tid, "redo")
        self.assertEqual((a["task_id"], b["duplicate"]), (b["task_id"], True))

    def test_feedback_on_a_superseded_result_names_the_newer_task(self):
        tid = self.finished()
        new = self.say(tid, "redo", "one")["task_id"]
        for verdict in ("redo", "accept"):
            r = self.say(tid, verdict, "two")
            self.assertFalse(r["ok"])
            self.assertIn(new, r["error"])

    def test_a_cancelled_round_does_not_block_another(self):
        tid = self.finished()
        new = self.say(tid, "redo", "one")["task_id"]
        store.set_state(self.ctx.conn, new, "cancelled", "owner")
        again = self.say(tid, "redo", "one")
        self.assertTrue(again["ok"], again)
        self.assertNotEqual(again["task_id"], new)

    def test_a_rule_that_held_the_first_request_also_holds_its_redo(self):
        mid = memory.propose(self.ctx.conn, self.ctx.vault, "rule", "global", "ask first", "ask first", source="owner",
                             keywords=["quiet"], effect={"hold": True}, actor="owner")
        memory.set_status(self.ctx.conn, self.ctx.vault, mid, "active", "owner")
        tid = self.finished()
        self.assertEqual(self.say(tid, "redo", "shorter")["state"], "waiting_decision")

    def test_a_tier_above_the_assistants_still_asks(self):
        tid = self.finished("paperdraft: publish the draft to the workshop site")
        r = self.say(tid, "redo", "wrong title")
        self.assertEqual((r["executor"], r["state"]), ("publish", "waiting_decision"))

    def test_a_remark_that_names_another_project_stays_with_the_task(self):
        tid = self.finished()
        self.assertEqual(self.say(tid, "redo", "kvlab: do it like there")["project"], "sidecar")

    def test_the_daily_limit_applies_and_leaves_no_verdict(self):
        tid = self.finished()
        self.edit(lambda c: c["principals"]["muse"].update(daily_submissions=0))
        self.assertFalse(self.say(tid, "redo")["ok"])
        self.assertIsNone(self.task(tid)["verdict"])
        self.assertEqual(self.events("feedback"), [])


class WhoMayTests(FeedbackBase):
    def test_the_owners_words_are_required_from_an_assistant(self):
        tid = self.finished()
        for line in ("feedback %s accept", "feedback %s redo", "feedback %s redo --owner-words ''"):
            self.assertFalse(self.muse(line % tid)["ok"])
        self.assertEqual(self.events("feedback"), [])

    def test_a_hidden_project_looks_like_no_task(self):
        tid = self.finished("homeledger: 对一下账")
        r = self.say(tid, "accept")
        self.assertEqual((r["ok"], r["error"]), (False, "no such task"))

    def test_an_assistant_that_may_not_relay_decisions_and_a_worker_are_refused(self):
        tid = self.finished()
        self.edit(lambda c: c["principals"]["muse"].pop("relay_owner_decisions"))
        self.assertFalse(self.say(tid, "accept")["ok"])
        self.assertFalse(gate.handle("worker", self.cfg_path, "feedback %s accept --owner-words x" % tid)["ok"])

    def test_the_owner_needs_words_only_to_redo(self):
        self.assertEqual(engine.feedback(self.ctx, "owner", self.finished(), "accept")["verdict"], "accepted")
        with self.assertRaises(engine.Refused):
            engine.feedback(self.ctx, "owner", self.finished(), "redo")

    def test_the_inbox_says_which_result_is_a_redo_and_how_to_pass_a_verdict_on(self):
        self.edit(lambda c: c["principals"]["muse"].update(reports_to_owner={"quiet_hours": [3, 4]}))
        tid = self.finished()
        new = self.say(tid, "redo")["task_id"]
        engine.complete(self.ctx, new, True, "shorter now", "test")
        with mock.patch.object(engine, "quiet_until", lambda *a: None):
            box = self.muse("inbox")
        self.assertEqual([m.get("redo_of") for m in box["messages"] if m["kind"] == "result"], [None, tid])
        self.assertIn("feedback <task id>", box["note"])


class LedgerTests(unittest.TestCase):
    def test_an_older_ledger_gains_the_two_columns(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.execute("CREATE TABLE tasks (id TEXT, kind TEXT)")
        self.assertEqual(sorted(store.migrate(conn)), ["tasks.redo_of", "tasks.verdict"])


class ReviewerTests(unittest.TestCase):
    BRIEF = {"owner_words": "second remark", "redo": {"first_request": "add a flag", "earlier_remarks": ["first remark"],
                                                      "last_result_quoted": "", "earlier_tasks": ["t-1"]}}

    def test_the_reviewer_judges_against_the_whole_request(self):
        for text in (review.request_text(self.BRIEF, "o", "a", "d"), review.answer_request_text(self.BRIEF, "a", False)):
            places = [text.index(w) for w in ("add a flag", "first remark", "second remark")]
            self.assertEqual(places, sorted(places))


FIRST = tw.executor("open('new.txt','w').write('one\\n')")
SECOND = tw.executor("open('second.txt','w').write(open('new.txt').read() + 'two\\n')")
ALONE = tw.executor("open('second.txt','w').write(str(os.path.exists('new.txt')))")


class RedoBranchTests(FeedbackBase):
    def redo(self, repo, tid, argv, **ex):
        new = self.say(tid, "redo", "also add the second file")["task_id"]
        out = worker.run_once(self.wcfg(repo, argv, **ex), self.local_call(), pathlib.Path(self.tmp) / ("run-" + new))
        return new, out, self.task(new)

    def test_a_redo_builds_on_the_branch_of_the_attempt_before_and_leaves_it_where_it_was(self):
        repo = self._repo()
        base = tw.git(repo, "rev-parse", "HEAD").strip()
        tid, _, _ = self.run_task(self.wcfg(repo, FIRST))
        tip = tw.git(repo, "rev-parse", "relay/" + tid).strip()
        before = tw.snapshot(repo)
        new, out, t = self.redo(repo, tid, SECOND)
        self.assertEqual((t["state"], out["branch"]), ("done", "relay/" + new), t["result_summary"])
        self.assertEqual(tw.git(repo, "rev-parse", "relay/%s^" % new).strip(), tip)
        self.assertEqual(tw.git(repo, "rev-parse", "relay/" + tid).strip(), tip)
        self.assertEqual(tw.git(repo, "show", "relay/%s:second.txt" % new), "one\ntwo\n")
        self.assertEqual(tw.snapshot(repo), before)
        self.assertEqual(out["added"], 2)  # the report covers the whole change since the base, as the review does
        self.assertIn("base: " + base[:7], t["result_summary"])
        self.assertIn("continues: relay/" + tid, t["result_summary"])

    def test_after_the_earlier_branch_was_merged_the_redo_starts_from_head(self):
        repo = self._repo()
        tid, _, _ = self.run_task(self.wcfg(repo, FIRST))
        tw.git(repo, "-c", "user.name=o", "-c", "user.email=o@invalid", "merge", "-q", "--no-ff", "-m", "m", "relay/" + tid)
        head = tw.git(repo, "rev-parse", "HEAD").strip()
        new, out, t = self.redo(repo, tid, SECOND)
        self.assertEqual(tw.git(repo, "rev-parse", "relay/%s^" % new).strip(), head)
        self.assertEqual(out["added"], 1)

    def test_without_the_earlier_branch_the_redo_starts_from_head_and_says_so(self):
        repo = self._repo()
        tid, _, _ = self.run_task(self.wcfg(repo, FIRST))
        tw.git(repo, "branch", "-D", "relay/" + tid)
        new, out, t = self.redo(repo, tid, ALONE)
        self.assertEqual(tw.git(repo, "show", "relay/%s:second.txt" % new), "False")
        self.assertIn("continues: nothing", t["result_summary"])

    def test_a_round_that_changed_nothing_is_skipped_when_looking_for_the_branch(self):
        repo = self._repo()
        a, _, _ = self.run_task(self.wcfg(repo, FIRST))
        b, _, _ = self.redo(repo, a, tw.executor("pass"))
        c, _, t = self.redo(repo, b, SECOND)
        self.assertIn("continues: relay/" + a, t["result_summary"])
        self.assertEqual(tw.git(repo, "show", "relay/%s:second.txt" % c), "one\ntwo\n")

    @unittest.skipUnless(confine.can_apply(), "needs the macOS sandbox, and not to be inside one already")
    def test_a_redo_that_leaves_the_earlier_breakage_in_still_fails_its_check(self):
        repo = self._repo()
        wcfg = self.wcfg(repo, FIRST)
        wcfg["projects"]["sidecar"]["check"] = tw.check("import os,sys; sys.exit(os.path.exists('new.txt'))")
        a = self.muse('submit --text "sidecar: make the change"')["task_id"]
        worker.run_once(wcfg, self.local_call(), pathlib.Path(self.tmp) / ("run-" + a))
        self.assertEqual(self.task(a)["state"], "failed")
        new = self.say(a, "redo", "still broken")["task_id"]
        wcfg["executors"]["claude"]["argv_in_tree"] = SECOND
        out = worker.run_once(wcfg, self.local_call(), pathlib.Path(self.tmp) / ("run-" + new))
        self.assertEqual((self.task(new)["state"], out["checks"]), ("failed", "failed"))


if __name__ == "__main__":
    unittest.main()
