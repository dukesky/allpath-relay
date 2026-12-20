"""A read-only executor that runs inside the sandbox (an agent whose own sandbox cannot nest, or that needs the
network), with its answer left in a file. Standard library only:  python3 -m unittest discover -s tests -v"""
import os
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import test_relay as tr  # noqa: E402
import test_workspace as tw  # noqa: E402
from relay import confine, worker  # noqa: E402


def researcher(code: str) -> list:
    """Reads the brief on stdin, runs code, writes its answer to {tmp}/answer.txt and prints noise on stdout."""
    return [tw.REAL_PY, "-I", "-c",
            "import json,os,sys; b=json.load(sys.stdin); out=[]\n" + code +
            "\nopen(sys.argv[1],'w').write('ANSWER for ' + b['task_id'] + ': ' + '; '.join(out))\n"
            "print('progress noise that is not the answer')", "{tmp}/answer.txt"]


@unittest.skipUnless(confine.can_apply(), "needs the macOS sandbox, and not to be inside one already")
class ConfinedExecutorTests(tw.WriteBase):
    def cfg(self, code, repo=None, **ex):
        spec = dict({"argv": researcher(code), "timeout_seconds": 30, "output_file": "{tmp}/answer.txt",
                     "confine": {"network": False}}, **ex)
        return {"name": "pro", "projects": {"sidecar": {"repo": str(repo)}} if repo else {},
                "executors": {"claude": spec}}

    def ask(self, wcfg, text="sidecar: look into something"):
        a = self.muse('submit --text "%s"' % text)
        out = worker.run_once(wcfg, self.local_call(), pathlib.Path(self.tmp) / ("run-" + a["task_id"]))
        return a["task_id"], out, self.task(a["task_id"])

    def test_the_answer_comes_from_the_output_file_not_the_noise(self):
        tid, out, t = self.ask(self.cfg("out.append('ok')"))
        self.assertEqual((t["state"], t["result_label"]), ("done", "reported"))
        self.assertEqual(t["result_summary"], "ANSWER for %s: ok" % tid)

    def test_it_cannot_read_or_write_outside_or_reach_the_network(self):
        outside = pathlib.Path(self.tmp) / "outside"
        outside.mkdir()
        (outside / "canary.txt").write_text("canary-4410", encoding="utf8")
        code = ("import socket\n"
                "for step in ('read','write','net','home'):\n"
                "    try:\n"
                "        if step == 'read': out.append(open(%r).read())\n"
                "        if step == 'write': open(%r,'w').write('x')\n"
                "        if step == 'net': socket.create_connection(('127.0.0.1', 9), timeout=2)\n"
                "        if step == 'home': os.listdir(%r)\n"
                "        out.append(step + ' allowed')\n"
                "    except Exception: out.append(step + ' blocked')\n"
                % (str(outside / "canary.txt"), str(outside / "w.txt"), str(pathlib.Path.home())))
        tid, out, t = self.ask(self.cfg(code))
        self.assertIn("read blocked; write blocked; net blocked; home blocked", t["result_summary"])
        self.assertNotIn("canary-4410", t["result_summary"])
        self.assertFalse((outside / "w.txt").exists())

    def test_it_reads_the_project_copy_when_there_is_one_but_cannot_change_it(self):
        repo = self._repo()
        code = ("out.append(open('README.md').read().strip())\n"
                "try:\n    open('README.md','w').write('x'); out.append('write allowed')\n"
                "except Exception: out.append('write blocked')\n")
        argv = researcher(code)
        tid, out, t = self.ask(self.cfg(code, repo=repo, argv_in_tree=argv))
        self.assertIn("tracked; write blocked", t["result_summary"])
        self.assertEqual((repo / "README.md").read_text(encoding="utf8"), "tracked\n")

    def test_no_answer_file_means_failed(self):
        spec = self.cfg("pass")
        spec["executors"]["claude"]["output_file"] = "{tmp}/missing.txt"
        tid, out, t = self.ask(spec)
        self.assertEqual(t["state"], "failed")
        self.assertIn("left no answer", t["result_summary"])

    def test_without_the_sandbox_it_is_not_run_at_all(self):
        marker = pathlib.Path(self.tmp) / "ran"
        real = confine.available
        confine.available = lambda: False
        self.addCleanup(setattr, confine, "available", real)
        tid, out, t = self.ask(self.cfg("open(%r,'w').write('x')" % str(marker)))
        self.assertEqual(t["state"], "failed")
        self.assertIn("not run", t["result_summary"])
        self.assertFalse(marker.exists())

    def test_a_relative_program_path_is_refused(self):
        spec = self.cfg("pass")
        spec["executors"]["claude"]["argv"][0] = "python3"
        tid, out, t = self.ask(spec)
        self.assertEqual(t["state"], "failed")


if __name__ == "__main__":
    unittest.main()
