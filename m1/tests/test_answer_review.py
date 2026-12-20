"""A second agent reads an answer, as it reads a change: confined, read-only, and its verdict is an opinion.
Standard library only:  python3 -m unittest discover -s tests -v"""
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import test_relay as tr  # noqa: E402
import test_workspace as tw  # noqa: E402
from relay import confine, engine, worker, workspace  # noqa: E402

ANSWER = "The README says: tracked. Nothing else is in it."


def answering(result: str = ANSWER, code: str = "") -> list:
    """A stand-in read-only executor: optionally runs code, then prints an answer like a real agent would."""
    return [tw.PY, "-c", "import json,os,sys; b=json.load(sys.stdin)\n" + code +
            "\nprint(json.dumps({'result': %r, 'session_id': 'sess-a'}))" % result]


@unittest.skipUnless(confine.can_apply(), "needs the macOS sandbox, and not to be inside one already")
class AnswerReviewTests(tw.WriteBase):
    def rcfg(self, repo, code, argv=None, review_by="second"):
        argv = argv or answering()
        ex = {"argv": argv, "argv_in_tree": argv, "timeout_seconds": 30}
        if review_by:
            ex["review_by"] = review_by
        cfg = {"name": "pro", "projects": {"sidecar": {"repo": str(repo)}} if repo else {},
               "executors": {"claude": ex}, "reviewers": {"second": tw.reviewer(code)}}
        return cfg

    def ask(self, wcfg, text="sidecar: what does the readme say"):
        a = self.muse('submit --text "%s"' % text)
        out = worker.run_once(wcfg, self.local_call(), pathlib.Path(self.tmp) / ("run-" + a["task_id"]))
        return a["task_id"], out, self.task(a["task_id"])

    def events(self, tid, kind):
        return [json.loads(r["data"]) for r in engine.Ctx(self.cfg_path).conn.execute(
            "SELECT data FROM events WHERE task_id=? AND kind=?", (tid, kind))]

    def test_an_approved_answer_is_labelled_reviewed_and_the_answer_comes_first(self):
        repo = self._repo()
        tid, out, t = self.ask(self.rcfg(repo, "print('VERDICT: approve\\nREADME.md does say tracked.')"))
        s = t["result_summary"]
        self.assertEqual((t["state"], t["result_label"], out["review"]), ("done", "reviewed", "approve"))
        self.assertTrue(s.startswith(ANSWER), s)
        after = s.partition(workspace.REVIEW_HEADER % "second")[2]
        self.assertIn("review: approve (by second", after)
        self.assertIn("README.md does say tracked.", after)
        self.assertEqual(self.events(tid, "review"), [{"by": "second", "verdict": "approve"}])

    def test_concerns_leave_the_answer_reported_and_the_task_done_with_the_reasons_shown(self):
        repo = self._repo()
        tid, out, t = self.ask(self.rcfg(repo, "print('VERDICT: concerns\\nThe README has one line; fine, but "
                                               "src/a.py was not mentioned.')"))
        self.assertEqual((t["state"], t["result_label"], out["review"]), ("done", "reported", "concerns"))
        self.assertIn("review: concerns (by second", t["result_summary"])
        self.assertIn("src/a.py was not mentioned.", t["result_summary"])
        self.assertEqual(self.events(tid, "review"), [{"by": "second", "verdict": "concerns"}])

    def test_the_reviewer_gets_the_request_and_the_answer_and_reads_the_project_copy_only(self):
        repo = self._repo()
        outside = pathlib.Path(self.tmp) / "outside"
        outside.mkdir()
        (outside / "canary.txt").write_text("canary-5512", encoding="utf8")
        code = ("import os\nok = all(s in req for s in ('sidecar: what does the readme say', %r, 'VERDICT: approve'))\n"
                "seen = open('README.md').read().strip()\nres = []\n"
                "for what, fn in (('write', lambda: open('README.md', 'w').write('x')),\n"
                "                 ('read', lambda: print(open(%r).read()))):\n"
                "    try:\n        fn(); res.append(what + ' allowed')\n"
                "    except Exception: res.append(what + ' blocked')\n"
                "print('VERDICT: approve\\ninputs=%%s saw: %%s; env=%%s; %%s' %% (ok, seen, os.path.exists('.env'), "
                "', '.join(res)))" % (ANSWER, str(outside / "canary.txt")))
        tid, out, t = self.ask(self.rcfg(repo, code))
        self.assertIn("inputs=True saw: tracked; env=False; write blocked, read blocked", t["result_summary"])
        self.assertNotIn("canary-5512", t["result_summary"])
        self.assertEqual((repo / "README.md").read_text(encoding="utf8"), "tracked\n")

    def test_without_a_project_folder_the_reviewer_works_in_an_empty_folder(self):
        tid, out, t = self.ask(self.rcfg(None, "import os\nprint('VERDICT: approve\\nfiles=%s' % os.listdir('.'))"))
        self.assertEqual((t["result_label"], out["review"]), ("reviewed", "approve"))
        self.assertIn("files=[]", t["result_summary"])

    def test_a_failed_or_empty_answer_is_not_reviewed(self):
        repo = self._repo()
        marker = "print('VERDICT: approve\\nreviewer-ran')"
        failing = [tw.PY, "-c", "import sys; print('half an answer'); sys.exit(3)"]
        tid, out, t = self.ask(self.rcfg(repo, marker, argv=failing))
        self.assertEqual((t["state"], out.get("review", "none")), ("failed", "none"))
        self.assertNotIn("reviewer-ran", t["result_summary"])
        self.assertNotIn(workspace.REVIEW_HEADER % "second", t["result_summary"])
        silent = [tw.PY, "-c", "pass"]
        tid, out, t = self.ask(self.rcfg(repo, marker, argv=silent), text="sidecar: again")
        self.assertEqual((t["state"], t["result_label"], out.get("review", "none")), ("done", "reported", "none"))
        self.assertEqual(self.events(tid, "review"), [])

    def test_a_long_answer_is_cut_and_the_verdict_survives_the_cap(self):
        repo = self._repo()
        long_answer = "A" * 5000
        tid, out, t = self.ask(self.rcfg(repo, "print('VERDICT: concerns\\n' + 'r' * 600 + ' end-of-reasons')",
                                         argv=answering(long_answer)))
        s = t["result_summary"]
        self.assertLessEqual(len(s), engine.MAX_SUMMARY)
        self.assertTrue(s.startswith("AAAA"))
        self.assertIn(worker.ANSWER_CUT, s)
        self.assertLess(s.index(worker.ANSWER_CUT), s.index(workspace.REVIEW_HEADER % "second"))
        self.assertIn("review: concerns (by second", s)
        self.assertIn("end-of-reasons", s)

    def test_a_reviewer_that_times_out_leaves_the_answer_reported(self):
        repo = self._repo()
        cfg = self.rcfg(repo, "import time; time.sleep(60)")
        cfg["reviewers"]["second"]["timeout_seconds"] = 2
        tid, out, t = self.ask(cfg)
        self.assertEqual((t["state"], t["result_label"], out["review"]), ("done", "reported", "not-run"))
        self.assertIn("review: not run (the reviewer timed out", t["result_summary"])
        self.assertTrue(t["result_summary"].startswith(ANSWER))
        self.assertEqual(self.events(tid, "review"), [])

    def test_an_unclear_review_leaves_the_answer_reported(self):
        repo = self._repo()
        tid, out, t = self.ask(self.rcfg(repo, "print('seems right')"))
        self.assertEqual((t["result_label"], out["review"]), ("reported", "unclear"))
        self.assertEqual(self.events(tid, "review"), [{"by": "second", "verdict": "unclear"}])

    def test_without_review_by_an_answer_is_reported_exactly_as_before(self):
        repo = self._repo()
        tid, out, t = self.ask(self.rcfg(repo, "print('VERDICT: approve')", review_by=None))
        self.assertEqual((t["result_summary"], t["result_label"]), (ANSWER, "reported"))


if __name__ == "__main__":
    unittest.main()
