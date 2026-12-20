"""Tests for tools/import_agent_memory.py. Synthetic fixtures only:  python3 -m unittest discover -s tests"""
import contextlib
import io
import json
import os
import pathlib
import shutil
import sys
import tempfile
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import import_agent_memory as imp  # noqa: E402
from relay import cli  # noqa: E402

from test_relay import make  # noqa: E402


def note(name="", description="", type_="feedback", body="Prefer small commits.", nested=True):
    head = ["---"]
    if name:
        head.append("name: " + name)
    if description:
        head.append("description: " + description)
    if type_:
        head += ["metadata:", "  type: " + type_] if nested else ["type: " + type_]
    head.append("---")
    return "\n".join(head) + "\n" + body + "\n"


class ImportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="relay-import-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = pathlib.Path(self.tmp) / "projects"
        self.repo = pathlib.Path(self.tmp) / "work" / "sidecar_repo"
        self.repo.mkdir(parents=True)
        self.worker = pathlib.Path(self.tmp) / "worker.json"
        self.worker.write_text(json.dumps({"projects": {"sidecar": {"repo": str(self.repo)}}}), encoding="utf8")
        self.state = pathlib.Path(self.tmp) / "state.json"
        self.mapped = self.folder(imp.slug_for(str(self.repo)))
        self.unmapped = self.folder(imp.slug_for(str(pathlib.Path(self.tmp) / "work" / "other")))

    def folder(self, slug):
        d = self.root / slug / "memory"
        d.mkdir(parents=True)
        return d

    def put(self, folder, fname, text):
        p = folder / fname
        p.write_text(text, encoding="utf8")
        return p

    def run_tool(self, *extra, worker=True):
        argv = ["--memory-root", str(self.root), "--state", str(self.state)]
        if worker:
            argv += ["--worker-config", str(self.worker)]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = imp.main(argv + list(extra))
        self.assertEqual(code, 0)
        out = buf.getvalue()
        self.assertNotIn(self.tmp, out)  # no absolute path ever reaches the output
        self.assertNotIn(os.path.realpath(self.tmp), out)
        return out

    def report(self, *extra, **kw):
        return json.loads(self.run_tool(*extra, **kw))

    # --- parsing and mapping -------------------------------------------------------------------------------------

    def test_both_front_matter_shapes_and_index_skipped(self):
        self.put(self.mapped, "a.md", note("a", "nested shape", "feedback"))
        self.put(self.mapped, "b.md", note("b", "flat shape", "reference", nested=False))
        self.put(self.mapped, "MEMORY.md", "- [a](a.md) index line\n")
        r = self.report()
        got = {p["file"]: (p["type"], p["scope"], p["title"]) for p in r["proposals"]}
        self.assertEqual(got, {"a.md": ("preference", "project:sidecar", "nested shape"),
                               "b.md": ("fact", "project:sidecar", "flat shape")})
        self.assertEqual(r["skipped"].get("index"), 1)

    def test_type_mapping(self):
        for t in ("feedback", "user", "project", "reference"):
            self.put(self.mapped, t + ".md", note(t, "d " + t, t))
        r = self.report()
        got = {p["file"]: p["type"] for p in r["proposals"]}
        self.assertEqual(got, {"feedback.md": "preference", "user.md": "fact", "project.md": "fact",
                               "reference.md": "fact"})

    def test_user_type_is_global_wherever_it_is(self):
        self.put(self.mapped, "u.md", note("u", "who I am", "user"))
        self.put(self.unmapped, "u2.md", note("u2", "who I am too", "user"))
        r = self.report()
        self.assertEqual({p["file"]: p["scope"] for p in r["proposals"]}, {"u.md": "global", "u2.md": "global"})

    def test_unmapped_folder_skipped_unless_included(self):
        self.put(self.unmapped, "f.md", note("f", "elsewhere", "feedback"))
        r = self.report()
        self.assertEqual(r["proposals"], [])
        self.assertEqual(r["skipped"].get("unmapped"), 1)
        r = self.report("--include-unmapped")
        self.assertEqual([(p["file"], p["scope"]) for p in r["proposals"]], [("f.md", "global")])

    def test_without_worker_config_everything_is_unmapped(self):
        self.put(self.mapped, "f.md", note("f", "here", "feedback"))
        r = self.report(worker=False)
        self.assertEqual(r["skipped"].get("unmapped"), 1)

    def test_missing_or_unknown_type_is_skipped(self):
        self.put(self.mapped, "n.md", "no front matter at all\n")
        self.put(self.mapped, "x.md", note("x", "odd", "mystery"))
        r = self.report()
        self.assertEqual(r["proposals"], [])
        self.assertEqual(r["skipped"].get("unreadable"), 1)
        self.assertEqual(r["skipped"].get("unknown_type"), 1)

    # --- caps and source -----------------------------------------------------------------------------------------

    def test_title_single_line_and_capped(self):
        self.put(self.mapped, "t.md", note("fallback", "x" * 100, "feedback"))
        self.put(self.mapped, "n.md", note("only a name", "", "feedback"))
        p = {p["file"]: p for p in self.report()["proposals"]}
        self.assertLessEqual(len(p["t.md"]["title"]), 60)
        self.assertNotIn("\n", p["t.md"]["title"])
        self.assertEqual(p["n.md"]["title"], "only a name")

    def test_body_capped_with_marker(self):
        self.put(self.mapped, "long.md", note("l", "long one", "feedback", body="a b " * 1000))
        self.put(self.mapped, "short.md", note("s", "short one", "feedback", body="kept verbatim\n\n- with a list"))
        p = {p["file"]: p for p in self.report()["proposals"]}
        self.assertIn(imp.CUT_MARKER, p["long.md"]["body"])
        self.assertLessEqual(len(p["long.md"]["body"]), imp.BODY_CAP + len(imp.CUT_MARKER))
        self.assertEqual(p["short.md"]["body"], "kept verbatim\n\n- with a list")

    def test_source_has_name_and_date_only(self):
        f = self.put(self.mapped, "s.md", note("s", "dated", "feedback"))
        ts = time.mktime((2026, 3, 4, 12, 0, 0, 0, 0, -1))
        os.utime(str(f), (ts, ts))
        p = self.report()["proposals"][0]
        self.assertEqual(p["source"], "imported:claude-code-memory s.md 2026-03-04")

    # --- hold-back screen ----------------------------------------------------------------------------------------

    def test_each_hold_back_pattern_triggers_and_shows_no_content(self):
        samples = {
            "ipv4": "reach it at 10.20.30.40 please",
            "ssh_key": "key is ssh-ed25519 AAAAexample",
            "private_key_block": "-----BEGIN OPENSSH PRIVATE KEY-----",
            "base64_run": "blob QWxhZGRpbjpvcGVuIHNlc2FtZQ9876543210abcdefghijkLMNOP end",
            "hex_run": "digest 0123456789abcdef0123456789abcdef here",
            "credential_value": "the api key: sk-not-a-real-one-123",
            "private_host": "open box-one.example.ts.net in a browser",
            "local_host": "the printer is office-printer.local today",
            "email": "write to someone@example.com about it",
            "home_path": "files under /Users/someone/stuff",
        }
        for i, (reason, text) in enumerate(sorted(samples.items())):
            self.put(self.mapped, "h%d.md" % i, note("h%d" % i, "SECRETTITLE%d" % i, "feedback", body=text))
        self.put(self.mapped, "ht.md", note("ht", "mail someone@example.org", "feedback", body="clean body"))
        out = self.run_tool()
        r = json.loads(out)
        self.assertEqual(r["proposals"], [])
        held = {h["file"]: h["reason"] for h in r["held_back"]}
        for i, (reason, text) in enumerate(sorted(samples.items())):
            self.assertIn(reason, held["h%d.md" % i])
            self.assertNotIn(text, out)
            self.assertNotIn("SECRETTITLE%d" % i, out)
        self.assertIn("email", held["ht.md"])
        self.assertNotIn("someone@example.org", out)
        for h in r["held_back"]:
            self.assertEqual(set(h), {"file", "reason"})

    def test_ordinary_text_is_not_held_back(self):
        body = ("Use 4-space indentation; version 3.9 and 3.12 both run. Ask before pushing. "
                "Keep the token budget small. See docs/MEMORY.md section 4.1.")
        self.put(self.mapped, "ok.md", note("ok", "plain rule", "feedback", body=body))
        r = self.report()
        self.assertEqual(r["held_back"], [])
        self.assertEqual(len(r["proposals"]), 1)

    def test_screened_patterns_are_a_readable_list(self):
        self.assertTrue(all(isinstance(n, str) and hasattr(p, "search") for n, p in imp.SCREEN))

    # --- state ---------------------------------------------------------------------------------------------------

    def test_state_makes_second_run_empty_and_changed_file_reappears(self):
        f = self.put(self.mapped, "a.md", note("a", "first", "feedback"))
        self.put(self.mapped, "b.md", note("b", "second", "feedback"))
        self.assertEqual(len(self.report()["proposals"]), 2)
        self.assertFalse(self.state.exists())  # the default report writes nothing
        marked = self.report("--mark-proposed")
        self.assertEqual(marked["marked"], 2)
        self.assertNotIn(self.tmp, self.state.read_text(encoding="utf8"))
        r = self.report()
        self.assertEqual(r["proposals"], [])
        self.assertEqual(r["skipped"].get("already_proposed"), 2)
        f.write_text(note("a", "first", "feedback", body="changed body"), encoding="utf8")
        r = self.report()
        self.assertEqual([p["file"] for p in r["proposals"]], ["a.md"])

    # --- summary -------------------------------------------------------------------------------------------------

    def test_summary_has_counts_only(self):
        self.put(self.mapped, "a.md", note("a", "TITLEONE", "feedback", body="BODYONE"))
        self.put(self.mapped, "u.md", note("u", "TITLETWO", "user", body="BODYTWO"))
        self.put(self.mapped, "h.md", note("h", "TITLETHREE", "feedback", body="1.2.3.4"))
        self.put(self.unmapped, "x.md", note("x", "TITLEFOUR", "feedback", body="BODYFOUR"))
        out = self.run_tool("--summary")
        for word in ("TITLE", "BODY", "a.md", "h.md"):
            self.assertNotIn(word, out)
        s = json.loads(out)
        self.assertEqual(s["proposals_by_scope"], {"project:sidecar": 1, "global": 1})
        self.assertEqual(s["proposals_by_type"], {"preference": 1, "fact": 1})
        self.assertEqual(s["held_back"], 1)
        self.assertEqual(s["skipped"].get("unmapped"), 1)

    # --- round trip through the owner's command line ------------------------------------------------------------

    def test_emitted_commands_round_trip_as_proposals(self):
        self.put(self.mapped, "a.md", note("a", "commit style", "feedback", body="-terse first line\n- then a list"))
        self.put(self.mapped, "u.md", note("u", "owner background", "user", body="Works in two languages."))
        out = self.run_tool("--emit-commands")
        lines = [json.loads(line) for line in out.splitlines() if line.strip()]
        self.assertEqual(len(lines), 2)
        cfg_dir = pathlib.Path(self.tmp) / "relay"
        cfg_dir.mkdir()
        cfg = make(str(cfg_dir))
        for argv in lines:
            self.assertEqual(argv[0], "mem-add")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(cli.main(["--config", cfg] + argv), 0, buf.getvalue())
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cli.main(["--config", cfg, "mem-list", "--status", "proposed"])
        items = json.loads(buf.getvalue())["items"]
        self.assertEqual(len(items), 2)
        shown = {}
        for it in items:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                cli.main(["--config", cfg, "mem-show", it["id"]])
            d = json.loads(buf.getvalue())
            shown[d["title"]] = d
        a, u = shown["commit style"], shown["owner background"]
        self.assertEqual((a["status"], a["type"], a["scope"]), ("proposed", "preference", "project:sidecar"))
        self.assertEqual((u["status"], u["type"], u["scope"]), ("proposed", "fact", "global"))
        self.assertTrue(a["source"].startswith("imported:claude-code-memory a.md "))
        self.assertEqual(a["body"], "-terse first line\n- then a list")
        self.assertEqual((a["keywords"], a["effect"]), ([], {}))


if __name__ == "__main__":
    unittest.main()
