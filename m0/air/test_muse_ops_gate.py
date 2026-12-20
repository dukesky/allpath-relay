"""python3 -m unittest m0/air/test_muse_ops_gate.py   (runs nothing real: commands are stubbed, files are temp files)"""
import base64
import importlib.machinery
import importlib.util
import io
import os
import pathlib
import tempfile
import types
import unittest

HERE = pathlib.Path(__file__).resolve().parent
loader = importlib.machinery.SourceFileLoader("muse_ops_gate", str(HERE / "muse-ops-gate"))
gate = importlib.util.module_from_spec(importlib.util.spec_from_loader("muse_ops_gate", loader))
loader.exec_module(gate)


class Recorder:
    def __init__(self, stdout="ok"):
        self.calls, self.stdout = [], stdout

    def __call__(self, argv, **kw):
        self.calls.append((argv, kw))
        return types.SimpleNamespace(stdout=self.stdout, stderr="", returncode=0)


class GateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.log = os.path.join(self.tmp, "muse-log.md")
        self.req = os.path.join(self.tmp, "requests.md")
        for p in (self.log, self.req):
            pathlib.Path(p).write_text("# header\n", encoding="utf8")
        gate.READS = {"log-read": self.log, "requests-read": self.req}
        gate.APPENDS = {"log-append": self.log, "request-append": self.req}

    def test_everything_else_is_refused_and_runs_nothing(self):
        marker = os.path.join(self.tmp, "pwned")
        attempts = [
            "", "bash", "cat ~/Projects/allpath-trading-agent/.env", "touch " + marker,
            "quick-check; touch " + marker, "quick-check && touch " + marker, "quick-check $(touch %s)" % marker,
            "daily-check --account paper", "uv run allpath-trade reviews --account paper approve 12",
            "launchctl kickstart -k gui/501/com.allpath.experiment-run", "log-append " + marker,
            "scp -t /tmp/x", "QUICK-CHECK", "quick-check\ntouch " + marker,
        ]
        for a in attempts:
            rec = Recorder()
            code, out = gate.handle(a, "x", rec)
            self.assertEqual(code, 1, a)
            self.assertEqual(rec.calls, [], a)
            self.assertNotIn(marker, out)
            self.assertTrue(out.startswith("not allowed"), a)
        self.assertFalse(os.path.exists(marker))
        self.assertEqual(pathlib.Path(self.log).read_text(encoding="utf8"), "# header\n")

    def test_checks_are_fixed_argument_lists_without_a_shell(self):
        rec = Recorder()
        code, out = gate.handle("quick-check", "", rec)
        self.assertEqual(code, 0)
        self.assertEqual(len(rec.calls), 3)
        rec = Recorder()
        gate.handle("  daily-check  ", "", rec)
        self.assertEqual(len(rec.calls), 10)
        forbidden = {"approve", "reject", "serve", "run", "check", "reset", "rearm", "chat", "kickstart", "set"}
        for argv, kw in rec.calls:
            self.assertIsInstance(argv, list)
            self.assertNotIn("shell", kw)
            self.assertTrue(argv[0].startswith("/"))
            self.assertFalse(forbidden & set(argv), argv)
            self.assertEqual(kw["env"], gate.ENV)

    def test_output_is_redacted(self):
        secret = "sk-" + "a" * 40
        rec = Recorder("token %s and https://x.example/approve?t=abc123 fine" % secret)
        _, out = gate.handle("quick-check", "", rec)
        self.assertNotIn(secret, out)
        self.assertNotIn("abc123", out)
        self.assertIn("https://x.example/approve?<redacted>", out)

    def test_filter_keeps_only_the_named_lines(self):
        rec = Recorder("\tstate = running\n\tprogram = /usr/bin/caffeinate\n\tpid = 2010\n")
        _, out = gate.handle("daily-check", "", rec)
        service = out.split("## service")[1].split("##")[0]
        self.assertIn("state = running", service)
        self.assertNotIn("caffeinate", service)

    def test_append_only_to_the_two_files(self):
        code, out = gate.handle("log-append", "## 2026-12-19 13:45 PT — daily — OK\nservice: running", Recorder())
        self.assertEqual(code, 0)
        text = pathlib.Path(self.log).read_text(encoding="utf8")
        self.assertTrue(text.startswith("# header\n"))
        self.assertIn("daily — OK", text)
        self.assertEqual(gate.handle("request-append", "x" * 9000, Recorder())[0], 1)
        self.assertEqual(gate.handle("request-append", "bad \x1b[31m colour", Recorder())[0], 1)
        self.assertEqual(gate.handle("request-append", "   ", Recorder())[0], 1)
        self.assertEqual(pathlib.Path(self.req).read_text(encoding="utf8"), "# header\n")
        self.assertIn("daily — OK", gate.handle("log-read", "", Recorder())[1])


class FakeSandbox:
    """Stands in for run_sandboxed: records calls and plays back scripted results."""

    def __init__(self, results, make_file=None):
        self.calls, self.results, self.make_file = [], list(results), make_file

    def __call__(self, argv, work, timeout):
        self.calls.append((argv, work, timeout))
        code, out, err = self.results.pop(0)
        if self.make_file and "--skip-download" not in argv:
            name, data = self.make_file
            pathlib.Path(work, name).write_bytes(data)
        return code, out, err


class FetchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        gate.WORK_BASE = os.path.join(self.tmp, "work")
        gate.LOCK = os.path.join(gate.WORK_BASE, "lock")
        gate.FETCH = os.path.join(self.tmp, "fetch")
        gate.CAPTIONS_SCRIPT = os.path.join(gate.FETCH, "air_captions.py")
        gate.AUDIT = os.path.join(self.tmp, "audit.log")
        self.out, self.err = io.BytesIO(), io.StringIO()

    def fetch(self, original, sandbox):
        return gate.fetch(original, self.out, self.err, sandbox)

    def leftovers(self):
        return [n for n in os.listdir(gate.WORK_BASE) if n.startswith("job-")] if os.path.isdir(gate.WORK_BASE) else []

    def test_malformed_requests_run_nothing(self):
        vid = "aB3_dE-6fG7"
        bad = [
            "captions", "captions en", "captions fr " + vid, "captions en https://youtu.be/" + vid,
            "captions en " + " ".join([vid] * 9), "captions en " + vid + "x", "captions en " + vid[:10],
            "captions en " + vid + ";id", "captions en " + vid + " $(id)", "captions en " + vid + "\nid",
            "captions en ../../../.ssh/id", "captions en --exec=id1234", "audio", "audio " + vid + " " + vid,
            "audio https://www.youtube.com/watch?v=" + vid, "audio " + vid + " --exec id", "audio -o/tmp/x.%(ext)s",
            "audio\t" + vid, "captions  en " + vid, "audio " + "a" * 300,
        ]
        for b in bad:
            box = FakeSandbox([])
            self.assertEqual(self.fetch(b, box), gate.E_REFUSED, b)
            self.assertEqual(box.calls, [], b)
            self.assertIsNone(gate.parse_fetch(b), b)
        self.assertEqual(self.out.getvalue(), b"")
        self.assertNotIn(vid, self.err.getvalue())  # the request is never echoed back

    def test_ids_starting_with_a_dash_cannot_become_options(self):
        self.assertEqual(gate.parse_fetch("audio -abcdefghij"), ("audio", None, ["-abcdefghij"]))
        box = FakeSandbox([(0, b"100\n", b""), (1, b"", b"ERROR: nope")])
        self.fetch("audio -abcdefghij", box)
        for argv, _, _ in box.calls:
            self.assertEqual(argv[-1], "https://www.youtube.com/watch?v=-abcdefghij")
        os.makedirs(gate.FETCH)
        pathlib.Path(gate.CAPTIONS_SCRIPT).write_text("")
        box = FakeSandbox([(0, b"{}", b"")])
        self.fetch("captions zh -abcdefghij", box)
        argv = box.calls[0][0]
        self.assertLess(argv.index("--"), argv.index("-abcdefghij"))

    def test_captions_needs_the_reviewed_script_and_maps_languages(self):
        vid = "aB3_dE-6fG7"
        self.assertEqual(self.fetch("captions en " + vid, FakeSandbox([])), gate.E_FAILED)
        self.assertIn("not installed", self.err.getvalue())
        os.makedirs(gate.FETCH)
        pathlib.Path(gate.CAPTIONS_SCRIPT).write_text("")
        box = FakeSandbox([(0, b'{"aB3_dE-6fG7": {"ok": true}}', b"")])
        self.assertEqual(self.fetch("captions en %s %s" % (vid, vid), box), 0)
        argv, work, _ = box.calls[0]
        self.assertEqual(argv[:5], [gate.CAPTIONS_PY, "-I", gate.CAPTIONS_SCRIPT, "--langs", "en,zh-Hant,zh-Hans"])
        self.assertEqual(argv[5:], ["--", vid, vid])
        self.assertTrue(work.startswith(os.path.realpath(gate.WORK_BASE)))
        self.assertEqual(self.out.getvalue(), b'{"aB3_dE-6fG7": {"ok": true}}')
        box = FakeSandbox([(0, b"{}", b"")])
        self.fetch("captions zh " + vid, box)
        self.assertEqual(box.calls[0][0][4], "zh-Hant,zh-Hans,en")
        self.assertEqual(self.leftovers(), [])

    def test_audio_longer_than_the_limit_is_not_downloaded(self):
        box = FakeSandbox([(0, b"2701\n", b"WARNING: x")])
        self.assertEqual(self.fetch("audio aB3_dE-6fG7", box), gate.E_TOO_LONG)
        self.assertEqual(len(box.calls), 1)
        self.assertEqual(self.out.getvalue(), b"duration_s=2701.0\n")
        self.assertEqual(self.leftovers(), [])

    def test_audio_is_sent_as_base64_after_the_duration_line(self):
        data = os.urandom(300000)
        box = FakeSandbox([(0, b"721\n", b""), (0, b"", b"")], make_file=("audio.m4a", data))
        self.assertEqual(self.fetch("audio aB3_dE-6fG7", box), 0)
        first, rest = self.out.getvalue().split(b"\n", 1)
        self.assertEqual(first, b"duration_s=721.0")
        self.assertEqual(base64.b64decode(rest), data)
        for argv, _, _ in box.calls:
            self.assertEqual(argv[0], gate.YTDLP)
            self.assertIn("--ignore-config", argv)
            self.assertFalse([a for a in argv if "cookies" in a or a.startswith("--exec")], argv)
        self.assertIn("--max-filesize", box.calls[1][0])
        self.assertEqual(self.leftovers(), [])

    def test_audio_failures_are_reported_and_cleaned_up(self):
        for results in ([(1, b"", b"ERROR: Video unavailable")], [(0, b"NA\n", b"")], [(None, b"", b"timed out")],
                        [(0, b"60\n", b""), (1, b"", b"ERROR: HTTP Error 403\x1b[0m")], [(0, b"60\n", b""), (0, b"", b"")]):
            self.out, self.err = io.BytesIO(), io.StringIO()
            code = self.fetch("audio aB3_dE-6fG7", FakeSandbox(results))
            self.assertEqual(code, gate.E_FAILED, results)
            self.assertNotIn("\x1b", self.err.getvalue())
            self.assertEqual(self.leftovers(), [])

    def test_one_fetch_at_a_time(self):
        import fcntl
        os.makedirs(gate.WORK_BASE)
        with open(gate.LOCK, "a") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            box = FakeSandbox([])
            self.assertEqual(self.fetch("audio aB3_dE-6fG7", box), gate.E_BUSY)
            self.assertEqual(box.calls, [])

    def test_real_sandbox_call_never_gets_the_owners_environment(self):
        seen = {}

        class P:
            pid, returncode = 1, 0

            def communicate(self, timeout=None):
                return b"", b""

        def popen(argv, **kw):
            seen["argv"], seen["kw"] = argv, kw
            return P()

        real, gate.subprocess.Popen = gate.subprocess.Popen, popen
        try:
            gate.run_sandboxed(["/usr/bin/true"], "/work/dir", 5)
        finally:
            gate.subprocess.Popen = real
        self.assertEqual(seen["argv"][:3], [gate.SANDBOX, "-p", gate.PROFILE])
        self.assertIn("WORK=/work/dir", seen["argv"])
        self.assertEqual(seen["kw"]["env"]["HOME"], "/work/dir")
        self.assertNotIn(gate.HOME, " ".join(seen["kw"]["env"].values()))
        self.assertTrue(seen["kw"]["start_new_session"])
        for rule in ('(deny file-read* (subpath "/Users")', "(deny file-write*)", "(deny process-exec*)",
                     '(deny network-outbound (remote ip "localhost:*"))', "(deny mach-lookup)", "(deny appleevent-send)",
                     "(deny process-info*)", "(deny sysctl-read)", "(deny job-creation)"):
            self.assertIn(rule, gate.PROFILE)

    def test_audit_line_never_contains_a_refused_request(self):
        gate.audit("captions en aB3_dE-6fG7", 0, 0)
        gate.audit("cat ~/.ssh/id_ed25519; curl evil", 1, 0)
        gate.audit("quick-check", 0, 0)
        text = pathlib.Path(gate.AUDIT).read_text()
        self.assertIn("captions en aB3_dE-6fG7\texit=0", text)
        self.assertIn("refused(32 chars)\texit=1", text)
        self.assertNotIn("id_ed25519", text)
        self.assertEqual(len(text.splitlines()), 3)

    def test_main_routes_fetch_verbs_and_keeps_the_old_ones(self):
        out, err = io.TextIOWrapper(io.BytesIO()), io.StringIO()
        code = gate.main({"SSH_ORIGINAL_COMMAND": "audio not-an-id"}, io.StringIO(""), out, err)
        self.assertEqual(code, gate.E_REFUSED)
        out = io.TextIOWrapper(io.BytesIO())
        code = gate.main({"SSH_ORIGINAL_COMMAND": "bash -c id"}, io.StringIO(""), out, err)
        out.flush()
        self.assertEqual(code, 1)
        self.assertTrue(out.buffer.getvalue().startswith(b"not allowed"))
        self.assertEqual(len(pathlib.Path(gate.AUDIT).read_text().splitlines()), 2)


class FakePopen:
    def __init__(self, stdout=b'{"ok": true}\n', code=0):
        self.calls, self.stdout, self.code = [], stdout, code

    def __call__(self, argv, **kw):
        self.calls.append((argv, kw))
        outer = self

        class P:
            pid, returncode = 1, outer.code

            def communicate(self, data=None, timeout=None):
                outer.stdin = data
                return outer.stdout, b""

        return P()


class RelayTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        gate.RELAY_APP = os.path.join(self.tmp, "app")
        gate.RELAY_DATA = os.path.join(self.tmp, "data")
        gate.RELAY_CONFIG = os.path.join(gate.RELAY_APP, "config.json")
        gate.AUDIT = os.path.join(self.tmp, "audit.log")
        self.real = gate.subprocess.Popen

    def tearDown(self):
        gate.subprocess.Popen = self.real

    def install(self):
        os.makedirs(gate.RELAY_APP)
        pathlib.Path(gate.RELAY_CONFIG).write_text("{}")

    def main(self, original, argv=(), stdin=b"", popen=None):
        gate.subprocess.Popen = popen or FakePopen()
        out, err = io.TextIOWrapper(io.BytesIO()), io.StringIO()
        code = gate.main({"SSH_ORIGINAL_COMMAND": original}, io.TextIOWrapper(io.BytesIO(stdin)), out, err, argv)
        out.flush()
        return code, out.buffer.getvalue().decode(), err.getvalue()

    def test_relay_requests_go_into_the_sandbox_as_data(self):
        self.install()
        box = FakePopen()
        text = 'submit --text "scratch: $(touch /tmp/x); rm -rf ~" --external-id a1'
        code, out, _ = self.main(text, popen=box)
        self.assertEqual((code, out), (0, '{"ok": true}\n'))
        argv, kw = box.calls[0]
        self.assertEqual(argv[:3], [gate.SANDBOX, "-p", gate.RELAY_PROFILE])
        self.assertEqual(argv[-4:], ["--principal", "muse", "--config", gate.RELAY_CONFIG])
        self.assertNotIn(text, argv)                      # the request is never an argument
        self.assertEqual(kw["env"]["SSH_ORIGINAL_COMMAND"], text)
        self.assertNotIn("shell", kw)
        self.assertEqual(kw["env"]["HOME"], gate.RELAY_DATA)
        self.assertEqual(box.stdin, b"")                  # the assistant's key never sends a body
        for rule in ("(deny network*)", '(deny file-read* (subpath "/Users")', "(deny file-write*)", "(deny mach-lookup)"):
            self.assertIn(rule, gate.RELAY_PROFILE)
        self.assertLess(gate.RELAY_PROFILE.index("(allow default)"), gate.RELAY_PROFILE.index("(deny network*)"))

    def test_the_key_decides_who_is_calling(self):
        self.install()
        for original in ("worker-next --executors claude", "worker-report --task t --lease l --status done"):
            box = FakePopen()
            code, out, _ = self.main(original, popen=box)          # assistant's key
            self.assertEqual((code, box.calls), (1, []))
            self.assertTrue(out.startswith("not allowed"))
        box = FakePopen()
        code, _, _ = self.main("worker-report --task t --lease l --status done", ["--principal", "worker"], b"summary", box)
        self.assertEqual(code, 0)
        self.assertEqual(box.calls[0][0][-4:], ["--principal", "worker", "--config", gate.RELAY_CONFIG])
        self.assertEqual(box.stdin, b"summary")
        for original in ("submit --text x", "digest", "quick-check", "log-append", "captions en aB3_dE-6fG7", "bash", ""):
            box = FakePopen()
            code, out, _ = self.main(original, ["--principal", "worker"], popen=box)   # worker's key
            self.assertEqual((code, box.calls), (1, []), original)
            self.assertIn("worker-next, worker-report, note", out)
        for argv in (["--principal", "owner"], ["--principal", "worker", "--x"], ["worker"]):
            box = FakePopen()
            self.main("worker-next --executors claude", argv, popen=box)  # anything else is the assistant
            self.assertEqual(box.calls, [])

    def test_worker_note_passes_its_text_through_and_only_for_the_worker(self):
        self.install()
        line = "note --project sidecar --source claude-code --session abc-123"
        box = FakePopen()
        code, _, _ = self.main(line, ["--principal", "worker"], b"last words", box)
        self.assertEqual(code, 0)
        argv, kw = box.calls[0]
        self.assertEqual(argv[-4:], ["--principal", "worker", "--config", gate.RELAY_CONFIG])
        self.assertEqual(kw["env"]["SSH_ORIGINAL_COMMAND"], line)
        self.assertEqual(box.stdin, b"last words")
        box = FakePopen()
        code, out, _ = self.main(line, popen=box)                    # assistant's key
        self.assertEqual((code, box.calls), (1, []))
        self.assertTrue(out.startswith("not allowed"))
        self.assertIn("relay:worker:note(%d chars)\texit=0" % len(line), pathlib.Path(gate.AUDIT).read_text())

    def test_refusals_before_anything_runs(self):
        box = FakePopen()
        code, _, err = self.main("digest", popen=box)
        self.assertEqual((code, box.calls), (gate.E_FAILED, []))
        self.assertIn("not installed", err)
        self.install()
        for bad in ("submit --text " + "x" * 7000, "submit --text a\x1b[31mb", "submit --text a\nb"):
            box = FakePopen()
            code, _, _ = self.main(bad, popen=box)
            self.assertEqual((code, box.calls), (gate.E_REFUSED, []), bad[:30])

    def test_relays_own_refusal_and_crashes_are_told_apart(self):
        self.install()
        code, out, _ = self.main("answer q1 yes", popen=FakePopen(b'{"ok": false, "error": "x"}\n', 1))
        self.assertEqual((code, out), (1, '{"ok": false, "error": "x"}\n'))
        code, _, err = self.main("digest", popen=FakePopen(b"", 65))
        self.assertEqual(code, gate.E_FAILED)
        self.assertIn("relay failed (65)", err)

    def test_audit_keeps_the_owners_words_out_of_the_log(self):
        self.install()
        self.main('submit --text "a private idea about my project"')
        self.main("worker-next --executors claude", ["--principal", "worker"])
        self.main("digest", ["--principal", "worker"])
        text = pathlib.Path(gate.AUDIT).read_text()
        self.assertNotIn("private idea", text)
        self.assertIn("relay:muse:submit(47 chars)\texit=0", text)
        self.assertIn("relay:worker:worker-next(30 chars)\texit=0", text)
        self.assertIn("relay:worker:refused(6 chars)\texit=1", text)


if __name__ == "__main__":
    unittest.main()
