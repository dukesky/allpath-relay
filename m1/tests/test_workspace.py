"""Tests for the write mode of the worker: an executor's changes come back as a new local branch and nothing else.
Standard library only:  python3 -m unittest discover -s tests -v"""
import os
import pathlib
import subprocess
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import test_relay as tr  # noqa: E402
from relay import worker, workspace  # noqa: E402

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


class WriteModeTests(tr.Base):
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
