"""Tests for the write mode of the worker: an executor's changes come back as a new local branch and nothing else.
Standard library only:  python3 -m unittest discover -s tests -v"""
import json
import os
import pathlib
import subprocess
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import test_relay as tr  # noqa: E402
from relay import confine, worker, workspace  # noqa: E402

PY = sys.executable


def executor(code: str, result: str = "I changed what was asked") -> list:
    """A stand-in executor that runs code inside the copy, then prints a result like a real agent would."""
    return [PY, "-c", "import json,os,sys; b=json.load(sys.stdin)\n" + code +
            "\nprint(json.dumps({'result': %r}))" % result]


EDIT_ADD_DELETE = executor(
    "open('README.md','w').write('tracked and edited\\n')\n"
    "open('new.txt','w').write('a new file\\n')\n"
    "os.remove(os.path.join('src','a.py'))")


def git(repo, *args) -> str:
    return subprocess.run(["git", "-C", str(repo)] + list(args), check=True, capture_output=True).stdout.decode()


def snapshot(repo) -> dict:
    """Everything a write task must leave alone in the real checkout."""
    files = {}
    for p in sorted(pathlib.Path(repo).rglob("*")):
        rel = str(p.relative_to(repo))
        if rel == ".git" or rel.startswith(".git" + os.sep):
            continue
        if p.is_symlink():
            files[rel] = "link:" + os.readlink(str(p))
        elif p.is_file():
            files[rel] = p.read_bytes()
    git_dir = pathlib.Path(repo) / ".git"
    return {"files": files, "status": git(repo, "status", "--porcelain", "--ignored"),
            "head": git(repo, "rev-parse", "HEAD"), "branch": git(repo, "symbolic-ref", "HEAD"),
            "index": (git_dir / "index").read_bytes(), "config": (git_dir / "config").read_bytes(),
            "HEAD": (git_dir / "HEAD").read_bytes()}


class WriteBase(tr.Base):
    _repo = tr.ExecutionTests._repo
    local_call = tr.ExecutionTests.local_call

    def wcfg(self, repo, argv, **ex):
        spec = dict({"argv": tr.ECHO, "argv_in_tree": argv, "mode": "write", "timeout_seconds": 30}, **ex)
        projects = {"sidecar": {"repo": str(repo)}} if repo else {}
        return {"name": "pro", "projects": projects, "executors": {"claude": spec}}

    def run_task(self, wcfg, text="sidecar: make the change", rundir=None):
        a = self.muse('submit --text "%s"' % text)
        out = worker.run_once(wcfg, self.local_call(), rundir or pathlib.Path(self.tmp) / ("run-" + a["task_id"]))
        return a["task_id"], out, self.task(a["task_id"])


class WriteModeTests(WriteBase):
    def test_changes_land_as_a_new_branch_on_top_of_the_base_and_nothing_else_moves(self):
        repo = self._repo()
        before = snapshot(repo)
        base = before["head"].strip()
        tid, out, t = self.run_task(self.wcfg(repo, EDIT_ADD_DELETE))
        branch = "relay/" + tid
        self.assertEqual((out["did"], out["ok"], out["view"], out["branch"]), ("ran", True, "write", branch))
        self.assertEqual((out["modified"], out["added"], out["deleted"]), (1, 1, 1))
        self.assertEqual(t["state"], "done")
        self.assertEqual(git(repo, "rev-parse", branch + "^").strip(), base)
        self.assertEqual(git(repo, "diff", "--name-status", "--no-renames", base, branch).split("\n")[:-1],
                         ["M\tREADME.md", "A\tnew.txt", "D\tsrc/a.py"])
        self.assertEqual(git(repo, "show", branch + ":README.md"), "tracked and edited\n")
        self.assertEqual(snapshot(repo), before)  # working files, status, index, HEAD, branch, config unchanged
        self.assertFalse((pathlib.Path(self.tmp) / ("run-" + tid) / "tree").exists())
        # what was left out of the copy is still in the commit, unchanged
        for path in ("art.png", "huge.txt", "link-out"):
            self.assertEqual(git(repo, "rev-parse", "%s:%s" % (base, path)),
                             git(repo, "rev-parse", "%s:%s" % (branch, path)))
        self.assertEqual(git(repo, "log", "-1", "--format=%an <%ae>", branch).strip(), "relay executor <relay@invalid>")

    def test_the_report_starts_with_what_the_worker_observed(self):
        repo = self._repo()
        tid, out, t = self.run_task(self.wcfg(repo, EDIT_ADD_DELETE))
        summary = t["result_summary"]
        self.assertTrue(summary.startswith(workspace.OBSERVED_HEADER), summary)
        head, sep, claim = summary.partition(workspace.CLAIM_HEADER)
        self.assertTrue(sep)
        self.assertIn("relay/" + tid, head)
        self.assertIn("project: sidecar", head)
        self.assertIn(git(repo, "rev-parse", "--short=7", "HEAD").strip(), head)
        self.assertIn("1 modified, 1 added, 1 deleted", head)
        self.assertIn("insertion", head)
        self.assertIn("checks: none run", head)
        self.assertIn("I changed what was asked", claim)
        self.assertNotIn("I changed what was asked", head)

    def test_links_git_internals_oversized_files_and_left_out_paths_are_refused(self):
        repo = self._repo()
        base = git(repo, "rev-parse", "HEAD").strip()
        argv = executor(
            "os.symlink('/etc/hosts', 'evil-link')\n"
            "os.makedirs('.git/hooks')\n"
            "open('.git/hooks/post-checkout','w').write('#!/bin/sh\\n')\n"
            "open('big.txt','w').write('y' * 1200000)\n"
            "open('art.png','wb').write(b'not the picture')\n"
            "open('ok.txt','w').write('fine\\n')")
        tid, out, t = self.run_task(self.wcfg(repo, argv))
        branch = "relay/" + tid
        self.assertEqual((out["ok"], out["branch"], out["added"]), (True, branch, 1))
        listing = git(repo, "ls-tree", "-r", "--name-only", branch).split("\n")
        self.assertIn("ok.txt", listing)
        for refused in ("evil-link", "big.txt", ".git/hooks/post-checkout"):
            self.assertNotIn(refused, listing)
        self.assertEqual(git(repo, "rev-parse", base + ":art.png"), git(repo, "rev-parse", branch + ":art.png"))
        head = t["result_summary"].partition(workspace.CLAIM_HEADER)[0]
        for refused in ("evil-link", "big.txt", ".git", "art.png"):
            self.assertIn(refused, head)
        self.assertIn("refused", head)

    def test_nothing_changed_means_no_branch_and_the_task_is_done(self):
        repo = self._repo()
        tid, out, t = self.run_task(self.wcfg(repo, executor("pass", "nothing to do")))
        self.assertEqual((out["ok"], out["branch"]), (True, None))
        self.assertEqual(t["state"], "done")
        self.assertIn("no files changed", t["result_summary"])
        self.assertEqual(git(repo, "branch", "--list", "relay/*").strip(), "")

    def test_too_many_changes_make_no_branch_and_the_task_fails(self):
        repo = self._repo()
        argv = executor("[open('f%d.txt' % i, 'w').write('x') for i in range(6)]")
        tid, out, t = self.run_task(self.wcfg(repo, argv, max_changed_files=5))
        self.assertEqual((out["ok"], out["branch"]), (False, None))
        self.assertEqual(t["state"], "failed")
        self.assertIn("limit", t["result_summary"])
        self.assertEqual(git(repo, "branch", "--list", "relay/*").strip(), "")

    def test_too_many_changed_bytes_make_no_branch(self):
        repo = self._repo()
        argv = executor("[open('f%d.txt' % i, 'w').write('x' * 600) for i in range(3)]")
        tid, out, t = self.run_task(self.wcfg(repo, argv, max_changed_bytes=1000))
        self.assertEqual((out["ok"], out["branch"], t["state"]), (False, None, "failed"))

    def test_a_project_without_a_folder_fails_with_a_plain_reason(self):
        tid, out, t = self.run_task(self.wcfg(None, EDIT_ADD_DELETE))
        self.assertEqual((out["ok"], out["branch"], t["state"]), (False, None, "failed"))
        self.assertIn("this worker has no folder for the project", t["result_summary"])

    def test_a_second_task_makes_a_second_branch_and_never_moves_the_first(self):
        repo = self._repo()
        tid1, out1, _ = self.run_task(self.wcfg(repo, EDIT_ADD_DELETE))
        first = git(repo, "rev-parse", out1["branch"])
        tid2, out2, _ = self.run_task(self.wcfg(repo, executor("open('second.txt','w').write('2\\n')")),
                                      text="sidecar: another change")
        self.assertNotEqual(out1["branch"], out2["branch"])
        self.assertEqual(git(repo, "rev-parse", out1["branch"]), first)
        self.assertEqual(git(repo, "rev-parse", out2["branch"] + "^").strip(), git(repo, "rev-parse", "HEAD").strip())

    def test_an_existing_branch_of_the_same_name_is_never_overwritten(self):
        repo = self._repo()
        a = self.muse('submit --text "sidecar: make the change"')
        git(repo, "branch", "relay/" + a["task_id"])
        before = git(repo, "rev-parse", "relay/" + a["task_id"])
        out = worker.run_once(self.wcfg(repo, EDIT_ADD_DELETE), self.local_call(), pathlib.Path(self.tmp) / "w")
        self.assertEqual((out["ok"], out["branch"]), (False, None))
        self.assertEqual(git(repo, "rev-parse", "relay/" + a["task_id"]), before)
        self.assertEqual(self.task(a["task_id"])["state"], "failed")

    def test_read_only_mode_still_throws_changes_away(self):
        repo = self._repo()
        before = snapshot(repo)
        wcfg = self.wcfg(repo, EDIT_ADD_DELETE)
        del wcfg["executors"]["claude"]["mode"]
        tid, out, t = self.run_task(wcfg)
        self.assertEqual((out["ok"], out["view"]), (True, "tree"))
        self.assertNotIn("branch", out)
        self.assertEqual(git(repo, "branch", "--list", "relay/*").strip(), "")
        self.assertEqual(snapshot(repo), before)
        self.assertFalse(t["result_summary"].startswith(workspace.OBSERVED_HEADER))

    def test_an_ignored_secret_never_reaches_the_copy_or_the_commit(self):
        repo = self._repo()
        argv = executor("open('seen.txt','w').write(str(os.path.exists('.env')))")
        tid, out, t = self.run_task(self.wcfg(repo, argv))
        self.assertEqual(git(repo, "show", out["branch"] + ":seen.txt"), "False")
        self.assertNotIn(".env", git(repo, "ls-tree", "-r", "--name-only", out["branch"]).split("\n"))
        self.assertNotIn("not-a-real-secret", t["result_summary"])

    def test_repository_hooks_are_never_run(self):
        repo = self._repo()
        marker = pathlib.Path(self.tmp) / "hook-ran"
        hooks = repo / ".git" / "hooks"
        hooks.mkdir(exist_ok=True)
        for name in ("pre-commit", "post-commit", "commit-msg", "reference-transaction", "post-index-change",
                     "post-checkout", "pre-push"):
            (hooks / name).write_text("#!/bin/sh\necho %s >> '%s'\n" % (name, marker), encoding="utf8")
            os.chmod(str(hooks / name), 0o755)
        tid, out, t = self.run_task(self.wcfg(repo, EDIT_ADD_DELETE))
        self.assertEqual((out["ok"], out["branch"]), (True, "relay/" + tid))
        self.assertFalse(marker.exists(), marker.read_text() if marker.exists() else "")

    def test_a_task_id_that_is_not_a_safe_branch_name_makes_no_branch(self):
        self.assertIsNone(workspace.branch_name("t-1234abcd/../x"))
        self.assertIsNone(workspace.branch_name("-x"))
        self.assertEqual(workspace.branch_name("t-1234abcd"), "relay/t-1234abcd")


if __name__ == "__main__":
    unittest.main()


REAL_PY = os.path.realpath(sys.executable)


def check(code: str, **over) -> dict:
    """A project check: a small program the worker runs, confined, in a clean copy of the new commit."""
    return dict({"argv": [REAL_PY, "-I", "-c", code], "timeout_seconds": 30}, **over)


@unittest.skipUnless(confine.can_apply(), "needs the macOS sandbox, and not to be inside one already")
class CheckTests(WriteBase):
    def checked(self, repo, code, argv=EDIT_ADD_DELETE, **over):
        cfg = self.wcfg(repo, argv)
        cfg["projects"]["sidecar"]["check"] = check(code, **over)
        return cfg

    def head(self, t):
        return t["result_summary"].partition(workspace.CLAIM_HEADER)[0]

    def test_a_passing_check_is_reported_as_observed_and_the_task_is_done(self):
        repo = self._repo()
        code = "import os,sys; sys.exit(0 if open('README.md').read() == 'tracked and edited\\n' and os.path.exists('new.txt') else 1)"
        tid, out, t = self.run_task(self.checked(repo, code))
        self.assertEqual((t["state"], out["checks"]), ("done", "passed"))
        self.assertIn("checks: passed (exit 0", self.head(t))
        self.assertIn("confined, no network", self.head(t))

    def test_a_check_the_change_broke_fails_the_task_but_keeps_the_branch(self):
        repo = self._repo()
        tid, out, t = self.run_task(self.checked(repo, "import os,sys; sys.exit(1 if os.path.exists('new.txt') else 0)"))
        self.assertEqual((t["state"], out["checks"], out["branch"]), ("failed", "failed", "relay/" + tid))
        self.assertIn("checks: FAILED (exit 1;", self.head(t))
        self.assertIn("passes on the base commit", self.head(t))
        self.assertTrue(git(repo, "rev-parse", "relay/" + tid).strip())

    def test_a_check_that_already_failed_before_the_change_does_not_fail_the_task(self):
        repo = self._repo()
        tid, out, t = self.run_task(self.checked(repo, "import sys; sys.exit(3)"))
        self.assertEqual((t["state"], out["checks"]), ("done", "failed-before"))
        self.assertIn("also fails on the base commit", self.head(t))

    def test_the_check_cannot_read_or_write_outside_its_copy_or_reach_the_network(self):
        repo = self._repo()
        outside = pathlib.Path(self.tmp) / "outside"
        outside.mkdir()
        (outside / "canary.txt").write_text("canary-5512", encoding="utf8")
        code = ("import socket,sys\n"
                "for step in ('read','write','net'):\n"
                "    try:\n"
                "        if step == 'read': print(open(%r).read())\n"
                "        if step == 'write': open(%r,'w').write('x')\n"
                "        if step == 'net': socket.create_connection(('127.0.0.1', %%d), timeout=2); print('connected')\n"
                "    except Exception as exc: print(step, 'blocked', type(exc).__name__)\n"
                % (str(outside / "canary.txt"), str(outside / "written.txt")))
        import socket
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        self.addCleanup(srv.close)
        rundir = pathlib.Path(self.tmp) / "run-check"
        tid, out, t = self.run_task(self.checked(repo, code % srv.getsockname()[1]), rundir=rundir)
        log = (rundir / "check-output.txt").read_text(encoding="utf8")
        self.assertEqual(out["checks"], "passed")
        self.assertNotIn("canary-5512", log + t["result_summary"])
        self.assertNotIn("connected", log)
        self.assertEqual([line.split()[:2] for line in log.splitlines()[:3]],
                         [["read", "blocked"], ["write", "blocked"], ["net", "blocked"]])
        self.assertFalse((outside / "written.txt").exists())

    def test_the_check_sees_the_new_commit_and_not_what_the_executor_left_lying_around(self):
        repo = self._repo()
        litter = executor("open('README.md','w').write('edited\\n')\nos.symlink('/etc/hosts', 'sneaky-link')")
        tid, out, t = self.run_task(self.checked(repo, "import os,sys; sys.exit(1 if os.path.lexists('sneaky-link') else 0)",
                                                 argv=litter))
        self.assertEqual(out["checks"], "passed")

    def test_a_check_that_hangs_is_stopped_and_counts_as_failed(self):
        repo = self._repo()
        code = "import os,time; time.sleep(0 if not os.path.exists('new.txt') else 60)"
        tid, out, t = self.run_task(self.checked(repo, code, timeout_seconds=2))
        self.assertEqual((t["state"], out["checks"]), ("failed", "failed"))
        self.assertIn("timed out after 2s", self.head(t))

    def test_without_confinement_the_check_is_not_run_at_all(self):
        repo = self._repo()
        marker = pathlib.Path(self.tmp) / "ran-unconfined"
        from relay import confine
        real = confine.available
        confine.available = lambda: False
        self.addCleanup(setattr, confine, "available", real)
        tid, out, t = self.run_task(self.checked(repo, "open(%r,'w').write('x')" % str(marker)))
        self.assertEqual((t["state"], out["checks"]), ("done", "not-run"))
        self.assertIn("checks: not run", self.head(t))
        self.assertFalse(marker.exists())

    def test_a_check_runs_in_the_subfolder_it_names_and_cannot_name_one_outside(self):
        repo = self._repo()
        edit = executor("open('README.md','w').write('edited\\n')")
        code = "import os,sys; sys.exit(0 if os.path.exists('a.py') and os.path.basename(os.getcwd()) == 'src' else 1)"
        tid, out, t = self.run_task(self.checked(repo, code, argv=edit, cwd="src"))
        self.assertEqual(out["checks"], "passed")
        tid, out, t = self.run_task(self.checked(repo, "print(1)", argv=edit, cwd="../.."), text="sidecar: again")
        self.assertEqual(out["checks"], "not-run")


def reviewer(code: str, **confine_spec) -> dict:
    """A stand-in second agent: reads the review request on standard input, prints its review."""
    return {"argv": [REAL_PY, "-I", "-c", "import sys; req = sys.stdin.read()\n" + code], "timeout_seconds": 30,
            "confine": dict({"network": False}, **confine_spec)}


@unittest.skipUnless(confine.can_apply(), "needs the macOS sandbox, and not to be inside one already")
class ReviewTests(WriteBase):
    def reviewed(self, repo, code, argv=EDIT_ADD_DELETE, check_code=None, **confine_spec):
        cfg = self.wcfg(repo, argv, review_by="second")
        cfg["reviewers"] = {"second": reviewer(code, **confine_spec)}
        if check_code:
            cfg["projects"]["sidecar"]["check"] = check(check_code)
        return cfg

    def events(self, tid, kind):
        return [json.loads(r["data"]) for r in tr.engine.Ctx(self.cfg_path).conn.execute(
            "SELECT data FROM events WHERE task_id=? AND kind=?", (tid, kind))]

    def test_an_approving_review_is_reported_and_the_result_is_labelled_reviewed(self):
        repo = self._repo()
        tid, out, t = self.run_task(self.reviewed(repo, "print('VERDICT: approve\\nDoes what was asked.')"))
        head = t["result_summary"].partition(workspace.CLAIM_HEADER)[0]
        self.assertEqual((t["state"], t["result_label"], out["review"]), ("done", "reviewed", "approve"))
        self.assertIn("review: approve (by second", head)
        self.assertIn("Does what was asked.", head.partition(workspace.REVIEW_HEADER % "second")[2])
        self.assertEqual(self.events(tid, "review"), [{"by": "second", "verdict": "approve"}])

    def test_a_review_with_concerns_leaves_the_label_at_reported_and_does_not_fail_the_task(self):
        repo = self._repo()
        tid, out, t = self.run_task(self.reviewed(repo, "print('VERDICT: concerns\\nIt deletes a file nobody asked about.')"))
        self.assertEqual((t["state"], t["result_label"], out["review"]), ("done", "reported", "concerns"))
        self.assertIn("review: concerns (by second", t["result_summary"])
        self.assertIn("It deletes a file nobody asked about.", t["result_summary"])
        self.assertEqual(self.events(tid, "review"), [{"by": "second", "verdict": "concerns"}])

    def test_a_review_without_a_verdict_line_counts_as_unclear(self):
        repo = self._repo()
        tid, out, t = self.run_task(self.reviewed(repo, "print('looks fine to me, VERDICT: approve maybe')"))
        self.assertEqual((t["result_label"], out["review"]), ("reported", "unclear"))

    def test_the_reviewer_is_given_the_request_the_diff_and_what_the_worker_observed(self):
        repo = self._repo()
        code = ("ok = all(s in req for s in ('sidecar: make the change', '+tracked and edited', 'new.txt', "
                "'1 modified, 1 added, 1 deleted', 'I changed what was asked'))\n"
                "print('VERDICT: approve' if ok else 'VERDICT: concerns\\nmissing input')")
        tid, out, t = self.run_task(self.reviewed(repo, code))
        self.assertEqual(out["review"], "approve", t["result_summary"])

    def test_the_reviewer_reads_the_new_commit_but_cannot_change_it_or_read_outside(self):
        repo = self._repo()
        outside = pathlib.Path(self.tmp) / "outside"
        outside.mkdir()
        (outside / "canary.txt").write_text("canary-9081", encoding="utf8")
        code = ("import os\nseen = open('README.md').read().strip()\nres = []\n"
                "for what, fn in (('write', lambda: open('README.md', 'w').write('x')),\n"
                "                 ('read', lambda: print(open(%r).read()))):\n"
                "    try:\n        fn(); res.append(what + ' allowed')\n"
                "    except Exception: res.append(what + ' blocked')\n"
                "print('VERDICT: approve\\nsaw: ' + seen + '; ' + ', '.join(res))" % str(outside / "canary.txt"))
        tid, out, t = self.run_task(self.reviewed(repo, code))
        self.assertIn("saw: tracked and edited; write blocked, read blocked", t["result_summary"])
        self.assertNotIn("canary-9081", t["result_summary"])
        self.assertEqual(git(repo, "show", "relay/%s:README.md" % tid), "tracked and edited\n")

    def test_a_change_that_fails_its_check_is_not_sent_for_review(self):
        repo = self._repo()
        marker = "print('VERDICT: approve\\nreviewer-ran')"
        tid, out, t = self.run_task(self.reviewed(repo, marker, check_code="import os,sys; sys.exit(1 if os.path.exists('new.txt') else 0)"))
        self.assertEqual((t["state"], out["review"]), ("failed", "not-run"))
        self.assertNotIn("reviewer-ran", t["result_summary"])

    def test_no_change_means_no_review(self):
        repo = self._repo()
        tid, out, t = self.run_task(self.reviewed(repo, "print('VERDICT: approve')", argv=executor("pass")))
        self.assertEqual((t["result_label"], out["review"]), ("reported", "none"))

    def test_a_reviewer_that_cannot_run_leaves_the_task_done_and_reported(self):
        repo = self._repo()
        cfg = self.reviewed(repo, "print('VERDICT: approve')")
        cfg["reviewers"]["second"]["argv"][0] = "relative-python"
        tid, out, t = self.run_task(cfg)
        self.assertEqual((t["state"], t["result_label"], out["review"]), ("done", "reported", "not-run"))
        self.assertIn("review: not run", t["result_summary"])
        cfg = self.reviewed(repo, "import time; time.sleep(60)")
        cfg["reviewers"]["second"]["timeout_seconds"] = 2
        tid, out, t = self.run_task(cfg, text="sidecar: again")
        self.assertEqual((t["result_label"], out["review"]), ("reported", "not-run"))
        self.assertIn("timed out", t["result_summary"])

    def test_a_long_review_is_cut_and_still_comes_before_the_executors_account(self):
        repo = self._repo()
        tid, out, t = self.run_task(self.reviewed(repo, "print('VERDICT: concerns\\n' + 'x' * 5000)"))
        s = t["result_summary"]
        self.assertLess(s.index(workspace.REVIEW_HEADER % "second"), s.index(workspace.CLAIM_HEADER))
        self.assertLess(s.count("x"), 900)

    def test_only_a_known_verdict_can_be_reported_and_only_approve_changes_the_label(self):
        a = self.muse('submit --text "sidecar: one"')
        b = tr.gate.handle("worker", self.cfg_path, "worker-next --executors claude")["brief"]
        bad = tr.gate.handle("worker", self.cfg_path, "worker-report --task %s --lease %s --status done --reviewed-by x "
                             "--verdict verified" % (a["task_id"], b["lease_id"]), "text")
        self.assertFalse(bad["ok"])
        ok = tr.gate.handle("worker", self.cfg_path, "worker-report --task %s --lease %s --status failed --reviewed-by x "
                            "--verdict approve" % (a["task_id"], b["lease_id"]), "text")
        self.assertTrue(ok["ok"])
        self.assertIsNone(self.task(a["task_id"])["result_label"])  # a failed task is never labelled reviewed
