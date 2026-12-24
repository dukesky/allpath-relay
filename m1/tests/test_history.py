"""D52: a project's whole session history becomes a few lasting memory items, which the assistant can read.
Standard library only:  python3 -m unittest discover -s tests -v"""
import json
import pathlib
import sys
import tempfile
import time
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "tools"))

import import_history as ih  # noqa: E402
import test_relay as tr  # noqa: E402
from relay import engine, memory  # noqa: E402
from test_progress import FAKE_SECRET, line  # noqa: E402

NOTE = {"type": "decision", "title": "No config file", "body": "Flags only, because there is one user."}


class ProgressMemoryTests(tr.Base):
    def add(self, scope="project:sidecar", type_="decision", title="No config file"):
        ctx = engine.Ctx(self.cfg_path)
        return memory.propose(ctx.conn, ctx.vault, type_, scope, title, "Flags only.", source="test", status="active")

    def flag(self, project, **kv):
        cfg = json.loads(pathlib.Path(self.cfg_path).read_text())
        cfg["projects"][project].update(kv)
        pathlib.Path(self.cfg_path).write_text(json.dumps(cfg))

    def test_progress_carries_this_projects_memory_and_no_other(self):
        self.add()
        self.add(scope="global", title="Global thing")
        self.add(scope="project:homeledger", title="Elsewhere")
        got = self.muse("progress sidecar")
        self.assertEqual([m["title"] for m in got["memory_quoted"]], ["No config file"])

    def test_an_unconfirmed_item_is_not_shown(self):
        ctx = engine.Ctx(self.cfg_path)
        memory.propose(ctx.conn, ctx.vault, "fact", "project:sidecar", "Maybe", "x", source="test")
        self.assertEqual(self.muse("progress sidecar")["memory_quoted"], [])

    def test_private_memory_is_counted_for_the_assistant_and_shown_to_the_owner(self):
        self.add()
        self.flag("sidecar", private_memory=True)
        got = self.muse("progress sidecar")
        self.assertNotIn("No config file", json.dumps(got))
        self.assertEqual(got["memory_private"], 1)
        own = engine.progress(engine.Ctx(self.cfg_path), "owner", "sidecar")
        self.assertEqual(len(own["memory_quoted"]), 1)

    def test_private_memory_must_be_true_or_false(self):
        cfg = json.loads(pathlib.Path(self.cfg_path).read_text())
        cfg["projects"]["sidecar"]["private_memory"] = "yes"
        self.assertTrue(any("private_memory" in p for p in engine.validate(cfg)))


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.t = time.time() - 200 * 86400

    def put(self, folder, *lines):
        d = self.root / folder
        d.mkdir(exist_ok=True)
        (d / "s.jsonl").write_text("\n".join(lines) + "\n", encoding="utf8")
        return d

    def test_worktrees_belong_to_the_project_and_neighbours_do_not(self):
        for name in ("-p-app", "-p-app--claude-worktrees-x", "-p-app-two"):
            self.put(name, line("user", "hi", self.t))
        got = [d.name for d in ih.folders(self.root, "/p/app")]
        self.assertEqual(got, ["-p-app", "-p-app--claude-worktrees-x"])

    def test_old_messages_are_read_once_redacted_and_work_messages_are_dropped(self):
        d = self.put("-p-app", line("user", "key " + FAKE_SECRET, self.t), line("user", "same words", self.t + 1),
                     line("user", "about ACME ranking", self.t + 2))
        e = self.put("-p-app--claude-worktrees-x", line("user", "same words", self.t + 1))
        said, dropped = ih.read([d, e], ["acme"])
        text = "".join(s[2] for s in said)
        self.assertEqual(len(said), 2)
        self.assertEqual(dropped, 1)
        self.assertNotIn(FAKE_SECRET, text)
        self.assertNotIn("ACME", text)

    def test_chunks_keep_everything_in_order(self):
        said = [(i, "owner", "m%d " % i + "x" * 90) for i in range(10)]
        parts = ih.chunks(said, 400)
        self.assertGreater(len(parts), 1)
        self.assertTrue(all(len(p) <= 400 for p in parts))
        joined = "".join(parts)
        self.assertEqual(sorted(range(10), key=lambda i: joined.index("m%d " % i)), list(range(10)))

    def test_notes_are_checked_item_by_item(self):
        raw = json.dumps({"items": [NOTE, dict(NOTE, type="rule"), dict(NOTE, title=""), dict(NOTE, body="ACME plan"),
                                    dict(NOTE, body="mail me at a@b.com"), "junk"]})
        kept, dropped = ih.clean("Sure: " + raw, ["acme"])
        self.assertEqual(kept[0], NOTE)
        self.assertEqual(len(kept) + dropped, 6)
        self.assertNotIn("a@b.com", json.dumps(kept))
        self.assertNotIn("ACME", json.dumps(kept))
        self.assertEqual({k["type"] for k in kept}, {"decision"})
        self.assertIsNone(ih.clean("no json here", [])[0])

    def test_each_part_builds_on_the_notes_so_far_and_a_bad_answer_stops(self):
        asked = []

        def model(text):
            asked.append(text)
            return json.dumps({"items": [dict(NOTE, title="after %d" % len(asked))]}) if len(asked) < 3 else "oops"
        got = ih.distil(["one", "two"], model, [])
        self.assertEqual(got[0]["title"], "after 2")
        self.assertIn("after 1", asked[1])
        with self.assertRaises(RuntimeError):
            ih.distil(["one", "two", "three"], lambda t: "oops", [])

    def test_apply_adds_and_confirms_before_it_retires_the_old_ones(self):
        calls, state = [], {"app": ["d-old"]}

        def ssh(argv):
            calls.append(argv)
            return {"id": "d-new"}
        ih.apply("app", [NOTE], state, ssh)
        self.assertEqual([c[0] for c in calls], ["mem-add", "mem-confirm", "mem-retire"])
        self.assertIn("project:app", calls[0])
        self.assertEqual(state["app"], ["d-new"])


if __name__ == "__main__":
    unittest.main()
