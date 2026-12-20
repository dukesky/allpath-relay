"""Notes about work done outside relay (for example a Claude Code session the owner ran by hand), and the hook
script that files them. Standard library only:  python3 -m unittest discover -s tests -v"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from relay import cli, engine, gate, store  # noqa: E402

PY = sys.executable
HOOK = ROOT / "deploy" / "claude-session-hook.py"

# A stand-in for the SSH hop: records what it was given, then hands the request to relay.gate as the worker.
FAKE_CONTROL = r'''
import json, sys
record, root, cfg, line = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
data = sys.stdin.read()
with open(record, "a", encoding="utf8") as fh:
    fh.write(json.dumps({"line": line, "stdin": data}) + "\n")
sys.path.insert(0, root)
from relay import gate
print(json.dumps(gate.handle("worker", cfg, line, data)))
'''


def make(tmp, **over):
    cfg = json.loads((ROOT / "config.example.json").read_text(encoding="utf8"))
    cfg.update(over)
    path = pathlib.Path(tmp) / "config.json"
    path.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf8")
    return str(path)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="relay-notes-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.cfg_path = make(self.tmp)
        self.ctx = engine.Ctx(self.cfg_path)

    def worker(self, line, stdin=""):
        return gate.handle("worker", self.cfg_path, line, stdin)

    def muse(self, line, stdin=""):
        return gate.handle("muse", self.cfg_path, line, stdin)

    def age(self, session, days):
        self.ctx.conn.execute("UPDATE notes SET created_at=created_at-?, updated_at=updated_at-? WHERE session=?",
                              (days * 86400, days * 86400, session))


class NoteVerbTests(Base):
    def test_worker_may_note_and_the_assistant_may_not(self):
        r = self.worker("note --project sidecar --source claude-code --session s1", "finished the parser")
        self.assertTrue(r["ok"], r)
        self.assertFalse(self.muse("note --project sidecar --source claude-code --session s2")["ok"])
        with self.assertRaises(engine.Refused):
            engine.note(self.ctx, "muse", "sidecar", "claude-code", "s3", "")
        rows = self.ctx.conn.execute("SELECT * FROM notes").fetchall()
        self.assertEqual([(r["project"], r["source"], r["session"], r["text"]) for r in rows],
                         [("sidecar", "claude-code", "s1", "finished the parser")])

    def test_the_worker_gains_nothing_else(self):
        for line in ('submit --text "sidecar x"', "digest", "inbox", "remember --text x", "status t-1"):
            self.assertFalse(self.worker(line)["ok"], line)

    def test_unknown_project_and_bad_fields_are_refused(self):
        self.assertFalse(self.worker("note --project nosuch --source claude-code --session s1")["ok"])
        self.assertFalse(self.worker("note --source claude-code --session s1")["ok"])
        self.assertFalse(self.worker("note --project sidecar --session s1")["ok"])
        for src in ("Claude", "a b", "x" * 40, "../x", ""):
            self.assertFalse(self.worker("note --project sidecar --source '%s'" % src)["ok"], src)
        self.assertFalse(self.worker("note --project sidecar --source cc --session '%s'" % ("s" * 200))["ok"])
        self.assertFalse(self.worker("note --project sidecar --source cc --session 'a;b c'")["ok"])
        self.assertEqual(self.ctx.conn.execute("SELECT COUNT(*) c FROM notes").fetchone()["c"], 0)

    def test_a_note_with_no_text_and_no_session_is_fine_and_text_is_capped(self):
        self.assertTrue(self.worker("note --project sidecar --source claude-code")["ok"])
        self.assertTrue(self.worker("note --project kvlab --source claude-code --session s9", "y" * 5000)["ok"])
        texts = {r["project"]: r["text"] for r in self.ctx.conn.execute("SELECT * FROM notes")}
        self.assertEqual(texts["sidecar"], "")
        self.assertEqual(len(texts["kvlab"]), engine.MAX_NOTE)
        self.assertEqual(engine.MAX_NOTE, 600)

    def test_same_source_and_session_replaces(self):
        self.worker("note --project sidecar --source claude-code --session s1", "first")
        self.worker("note --project sidecar --source claude-code --session s1", "second")
        self.worker("note --project sidecar --source codex --session s1", "other source")
        rows = self.ctx.conn.execute("SELECT source, text FROM notes ORDER BY source").fetchall()
        self.assertEqual([tuple(r) for r in rows], [("claude-code", "second"), ("codex", "other source")])

    def test_daily_limit_counts_every_write(self):
        cfg = json.loads(pathlib.Path(self.cfg_path).read_text(encoding="utf8"))
        cfg["principals"]["worker"]["daily_notes"] = 3
        pathlib.Path(self.cfg_path).write_text(json.dumps(cfg), encoding="utf8")
        for i in range(3):
            self.assertTrue(self.worker("note --project sidecar --source cc --session same")["ok"])
        r = self.worker("note --project sidecar --source cc --session other")
        self.assertFalse(r["ok"])
        self.assertIn("limit", r["error"])

    def test_default_daily_limit_is_100(self):
        for i in range(100):
            self.assertIn("note_id", engine.note(self.ctx, "worker", "sidecar", "cc", "s%d" % i, ""))
        with self.assertRaises(engine.Refused):
            engine.note(self.ctx, "worker", "sidecar", "cc", "s100", "")

    def test_event_log_verifies_and_keeps_the_text_out(self):
        self.worker("note --project sidecar --source claude-code --session s1", "a private sentence")
        self.worker("note --project sidecar --source claude-code --session s1", "another private sentence")
        ok, n, bad = store.verify_chain(self.ctx.conn)
        self.assertTrue(ok and n >= 2, (ok, n, bad))
        logged = " ".join(r["data"] for r in self.ctx.conn.execute("SELECT data FROM events WHERE kind='note'"))
        self.assertNotIn("private", logged)
        self.assertEqual(self.ctx.conn.execute("SELECT COUNT(*) c FROM events WHERE kind='note'").fetchone()["c"], 2)

    def test_no_inbox_message_per_note(self):
        self.worker("note --project sidecar --source claude-code --session s1", "x")
        self.assertEqual(engine.inbox(self.ctx, "owner"), [])
        self.assertEqual(engine.inbox(self.ctx, "muse"), [])


class DigestTests(Base):
    def test_elsewhere_respects_visibility(self):
        self.worker("note --project sidecar --source claude-code --session vis", "seen")
        self.worker("note --project homeledger --source claude-code --session hid", "restricted")
        cfg = json.loads(pathlib.Path(self.cfg_path).read_text(encoding="utf8"))
        cfg["projects"]["other"] = {"title": "Not shared with the assistant"}
        pathlib.Path(self.cfg_path).write_text(json.dumps(cfg), encoding="utf8")
        self.worker("note --project other --source claude-code --session oth", "not shared")
        d = self.muse("digest")
        self.assertEqual([e["session"] for e in d["elsewhere"]], ["vis"])
        e = d["elsewhere"][0]
        self.assertEqual(set(e), {"project", "source", "session", "when", "note_quoted"})
        self.assertEqual((e["project"], e["source"], e["note_quoted"]), ("sidecar", "claude-code", "seen"))
        self.assertRegex(e["when"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d")
        self.assertNotIn("restricted", json.dumps(d))
        self.assertNotIn("not shared", json.dumps(d))
        owner = {e["session"] for e in engine.digest(engine.Ctx(self.cfg_path), "owner")["elsewhere"]}
        self.assertEqual(owner, {"vis", "hid", "oth"})

    def test_elsewhere_is_last_seven_days_newest_first_at_most_ten(self):
        for i in range(12):
            self.worker("note --project sidecar --source claude-code --session s%02d" % i)
            self.age("s%02d" % i, (12 - i) * 0.01)   # s11 newest
        self.worker("note --project sidecar --source claude-code --session old")
        self.age("old", 8)
        got = [e["session"] for e in self.muse("digest")["elsewhere"]]
        self.assertEqual(got, ["s%02d" % i for i in range(11, 1, -1)])

    def test_owner_cli_lists_notes(self):
        self.worker("note --project sidecar --source claude-code --session s1", "hello")
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cli.main(["--config", self.cfg_path, "notes"])
        self.assertEqual(code, 0)
        items = json.loads(buf.getvalue())["notes"]
        self.assertEqual([(i["project"], i["session"], i["note_quoted"]) for i in items], [("sidecar", "s1", "hello")])


class HookTests(Base):
    def setUp(self):
        super().setUp()
        self.repo = pathlib.Path(self.tmp) / "checkouts" / "sidecar"
        (self.repo / "src").mkdir(parents=True)
        self.record = pathlib.Path(self.tmp) / "record.jsonl"
        fake = pathlib.Path(self.tmp) / "fake_control.py"
        fake.write_text(FAKE_CONTROL, encoding="utf8")
        self.wcfg = {"name": "dev", "control": [PY, str(fake), str(self.record), str(ROOT), self.cfg_path],
                     "state_dir": str(pathlib.Path(self.tmp) / "state"),
                     "executors": {}, "projects": {"sidecar": {"repo": str(self.repo)}}}
        self.transcript = pathlib.Path(self.tmp) / "t.jsonl"
        lines = [
            {"type": "user", "message": {"role": "user", "content": "please do it"}},
            {"type": "assistant", "isSidechain": False,
             "message": {"role": "assistant", "content": [{"type": "text", "text": "Z" * 500}]}},
            {"type": "assistant", "isSidechain": True,
             "message": {"role": "assistant", "content": [{"type": "text", "text": "subagent words"}]}},
            {"type": "assistant", "isSidechain": False,
             "message": {"role": "assistant", "content": [{"type": "tool_use", "name": "Read", "input": {}}]}},
        ]
        self.transcript.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf8")

    def run_hook(self, payload, wcfg=None, raw=None):
        path = pathlib.Path(self.tmp) / "worker.json"
        path.write_text(json.dumps(wcfg or self.wcfg), encoding="utf8")
        env = dict(os.environ, RELAY_WORKER_CONFIG=str(path))
        data = raw if raw is not None else json.dumps(payload)
        return subprocess.run([PY, str(HOOK)], input=data, capture_output=True, text=True, env=env, timeout=30)

    def payload(self, cwd, **over):
        p = {"session_id": "abc-123", "transcript_path": str(self.transcript), "cwd": str(cwd),
             "hook_event_name": "SessionEnd", "reason": "prompt_input_exit"}
        p.update(over)
        return p

    def sent(self):
        if not self.record.exists():
            return []
        return [json.loads(x) for x in self.record.read_text(encoding="utf8").splitlines()]

    def test_reports_a_session_inside_a_configured_repo_with_no_text_by_default(self):
        p = self.run_hook(self.payload(self.repo / "src"))
        self.assertEqual((p.returncode, p.stdout), (0, ""))
        sent = self.sent()
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0]["stdin"], "")
        self.assertIn("note --project sidecar --source claude-code --session abc-123", sent[0]["line"])
        d = self.muse("digest")
        self.assertEqual([(e["project"], e["session"], e["note_quoted"]) for e in d["elsewhere"]],
                         [("sidecar", "abc-123", "")])

    def test_ignores_a_session_outside_every_repo(self):
        for cwd in (pathlib.Path(self.tmp), pathlib.Path(self.tmp) / "checkouts" / "sidecar-other",
                    pathlib.Path(self.wcfg["state_dir"]) / "runs" / "x"):
            p = self.run_hook(self.payload(cwd))
            self.assertEqual((p.returncode, p.stdout), (0, ""))
        self.assertEqual(self.sent(), [])

    def test_a_relay_run_folder_inside_a_repo_is_still_ignored(self):
        wcfg = dict(self.wcfg, state_dir=str(self.repo / "state"))
        p = self.run_hook(self.payload(self.repo / "state" / "runs" / "r1" / "tree"), wcfg)
        self.assertEqual(p.returncode, 0)
        self.assertEqual(self.sent(), [])

    def test_sends_the_capped_last_message_only_when_enabled(self):
        wcfg = dict(self.wcfg, session_notes={"include_last_message": True})
        self.run_hook(self.payload(self.repo), wcfg)
        self.assertEqual(self.sent()[0]["stdin"], "Z" * 300)
        self.run_hook(self.payload(self.repo, hook_event_name="Stop", session_id="s2",
                                   last_assistant_message="done: " + "q" * 400), wcfg)
        self.assertEqual(self.sent()[1]["stdin"], "done: " + "q" * 294)
        self.run_hook(self.payload(self.repo, session_id="s3"),
                      dict(self.wcfg, session_notes={"include_last_message": "yes"}))   # only literal true
        self.assertEqual(self.sent()[2]["stdin"], "")

    def test_silent_and_exit_zero_on_failure_or_garbage(self):
        bad = dict(self.wcfg, control=[PY, "-c", "import sys; sys.stderr.write('boom'); sys.exit(3)"])
        for wcfg, raw in ((bad, None), (dict(self.wcfg, control=["/nonexistent/ssh"]), None),
                          (self.wcfg, "not json {"), (self.wcfg, "[1, 2]"), (self.wcfg, ""),
                          (self.wcfg, json.dumps({"cwd": 5})), (self.wcfg, json.dumps({"session_id": "x"}))):
            p = self.run_hook(self.payload(self.repo), wcfg, raw)
            self.assertEqual((p.returncode, p.stdout, p.stderr), (0, "", ""), raw)
        path = pathlib.Path(self.tmp) / "worker.json"
        path.write_text("{broken", encoding="utf8")
        p = subprocess.run([PY, str(HOOK)], input=json.dumps(self.payload(self.repo)), capture_output=True, text=True,
                           env=dict(os.environ, RELAY_WORKER_CONFIG=str(path)), timeout=30)
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, "", ""))

    def test_gives_up_on_a_hanging_transport(self):
        import time
        slow = dict(self.wcfg, control=[PY, "-c", "import time; time.sleep(60)"])
        env_budget = os.environ.get("RELAY_HOOK_BUDGET")
        os.environ["RELAY_HOOK_BUDGET"] = "2"
        try:
            started = time.time()
            p = self.run_hook(self.payload(self.repo), slow)
        finally:
            if env_budget is None:
                os.environ.pop("RELAY_HOOK_BUDGET")
            else:
                os.environ["RELAY_HOOK_BUDGET"] = env_budget
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, "", ""))
        self.assertLess(time.time() - started, 10)


if __name__ == "__main__":
    unittest.main()
