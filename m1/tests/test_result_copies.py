"""D46: the assistant hears when any task it may see finishes, not only the ones it filed.
Standard library only:  python3 -m unittest discover -s tests -v"""
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import test_relay as tr  # noqa: E402
from relay import engine  # noqa: E402


class CopyBase(tr.Base):
    def configure(self, change):
        cfg = json.loads(pathlib.Path(self.cfg_path).read_text(encoding="utf8"))
        change(cfg)
        pathlib.Path(self.cfg_path).write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf8")
        self.ctx = engine.Ctx(self.cfg_path)

    def setUp(self):
        super().setUp()
        self.set_default("sidecar", "fake")
        self.set_default("homeledger", "fake")

    def copy_on(self, cfg):
        cfg["principals"]["muse"]["copy_results"] = True

    def owner_files(self, text, project):
        ctx = engine.Ctx(self.cfg_path)
        r = engine.submit(ctx, "owner", text, project_hint=project)
        engine.tick(engine.Ctx(self.cfg_path))
        return r["task_id"]

    def muse_results(self):
        return [m for m in self.muse("inbox")["messages"] if m["kind"] == "result"]


class WithoutCopyTests(CopyBase):
    def test_an_owner_task_is_not_sent_to_the_assistant_by_default(self):
        self.owner_files("sidecar: add a --quiet flag", "sidecar")
        self.assertEqual(self.muse_results(), [])


class CopyTests(CopyBase):
    def setUp(self):
        super().setUp()
        self.configure(self.copy_on)

    def test_an_owner_task_in_a_visible_project_reaches_the_assistant(self):
        tid = self.owner_files("sidecar: add a --quiet flag", "sidecar")
        box = self.muse_results()
        self.assertEqual([m["task_id"] for m in box], [tid])
        self.assertEqual((box[0]["filed_by"], box[0]["project"], box[0]["ok"]), ("owner", "sidecar", True))
        self.assertIn("--quiet", box[0]["request_quoted"])
        self.assertIn(tid, box[0]["summary_quoted"])

    def test_a_restricted_project_is_never_copied(self):
        self.owner_files("homeledger: reconcile last month", "homeledger")
        self.assertEqual(self.muse_results(), [])

    def test_its_own_task_arrives_once(self):
        r = self.muse('submit --text "sidecar: add a --dry-run option"')
        engine.tick(engine.Ctx(self.cfg_path))
        self.assertEqual([m["task_id"] for m in self.muse_results()], [r["task_id"]])

    def test_the_owner_still_gets_its_own_copy_and_acks_are_separate(self):
        tid = self.owner_files("sidecar: add a --quiet flag", "sidecar")
        ctx = engine.Ctx(self.cfg_path)
        owner_box = [m for m in engine.inbox(ctx, "owner") if m["kind"] == "result"]
        self.assertEqual([m["task_id"] for m in owner_box], [tid])
        mid = self.muse_results()[0]["message_id"]
        self.assertEqual(self.muse("ack " + mid)["acked"], 1)
        self.assertEqual(self.muse_results(), [])
        self.assertEqual(len([m for m in engine.inbox(engine.Ctx(self.cfg_path), "owner") if m["kind"] == "result"]), 1)

    def test_the_assistant_cannot_ack_the_owners_message(self):
        self.owner_files("sidecar: add a --quiet flag", "sidecar")
        owner_mid = [m for m in engine.inbox(engine.Ctx(self.cfg_path), "owner") if m["kind"] == "result"][0]
        self.assertEqual(self.muse("ack " + owner_mid["message_id"])["acked"], 0)

    def test_a_failure_is_copied_too(self):
        ctx = engine.Ctx(self.cfg_path)
        r = engine.submit(ctx, "owner", "sidecar: something", project_hint="sidecar")
        engine.complete(engine.Ctx(self.cfg_path), r["task_id"], False, "it broke", "relay")
        box = self.muse_results()
        self.assertEqual((box[-1]["task_id"], box[-1]["ok"]), (r["task_id"], False))


class ValidationTests(CopyBase):
    def test_copy_results_must_be_a_boolean(self):
        cfg = json.loads(pathlib.Path(self.cfg_path).read_text(encoding="utf8"))
        cfg["principals"]["muse"]["copy_results"] = "yes"
        self.assertTrue(any("copy_results" in p for p in engine.validate(cfg)))


if __name__ == "__main__":
    unittest.main()
