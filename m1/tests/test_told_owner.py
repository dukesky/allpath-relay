"""D47: a result the assistant should report cannot be used up without the owner hearing of it.
Standard library only:  python3 -m unittest discover -s tests -v"""
import json
import pathlib
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import test_relay as tr  # noqa: E402
from relay import engine, store  # noqa: E402


def at(hour):
    """store.now() frozen at this local hour tomorrow, so it is later than anything the test filed."""
    d = time.localtime(time.time() + 86400)
    t = time.mktime((d.tm_year, d.tm_mon, d.tm_mday, hour, 14, 0, 0, 0, -1))
    return mock.patch.object(store, "now", lambda: t)


class ToldOwnerTests(tr.Base):
    def setUp(self):
        super().setUp()
        self.set_default("sidecar", "fake")
        cfg = json.loads(pathlib.Path(self.cfg_path).read_text(encoding="utf8"))
        cfg["principals"]["muse"].update(copy_results=True, reports_to_owner={"quiet_hours": [23, 8]})
        pathlib.Path(self.cfg_path).write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf8")
        self.assertEqual(engine.validate(cfg), [])
        ctx = engine.Ctx(self.cfg_path)
        engine.submit(ctx, "owner", "sidecar: add a --quiet flag", project_hint="sidecar")
        engine.tick(engine.Ctx(self.cfg_path))
        self.mid = engine.inbox(engine.Ctx(self.cfg_path), "muse")[0]["message_id"]

    def told(self):
        return engine.Ctx(self.cfg_path).conn.execute("SELECT actor FROM events WHERE kind='told_owner'").fetchall()

    def test_a_nightly_job_can_neither_see_nor_use_up_a_result(self):
        for hour in (23, 3, 7):
            with at(hour):
                r = self.muse("inbox")
                self.assertEqual((r["messages"], r["held"]), ([], 1))
                self.assertFalse(self.muse("ack %s --told-owner" % self.mid)["ok"])
        with at(8):
            self.assertEqual([m["message_id"] for m in self.muse("inbox")["messages"]], [self.mid])

    def test_ack_without_saying_the_owner_was_told_is_refused(self):
        with at(12):
            r = self.muse("ack " + self.mid)
            self.assertFalse(r["ok"])
            self.assertIn("--told-owner", r["error"])
            self.assertEqual(len(self.muse("inbox")["messages"]), 1)
        self.assertEqual(self.told(), [])

    def test_ack_after_telling_is_accepted_and_recorded(self):
        with at(12):
            self.assertIn("--told-owner", self.muse("inbox")["note"])
            self.assertEqual(self.muse("ack %s --told-owner" % self.mid)["acked"], 1)
            self.assertEqual(self.muse("inbox"), {"ok": True, "messages": []})
        self.assertEqual([r["actor"] for r in self.told()], ["muse"])
        self.assertTrue(store.verify_chain(engine.Ctx(self.cfg_path).conn)[0])

    def test_the_owners_own_inbox_is_unaffected_at_night(self):
        with at(3):
            ctx = engine.Ctx(self.cfg_path)
            box = engine.inbox(ctx, "owner")
            self.assertEqual(engine.ack(ctx, "owner", [box[0]["message_id"]]), 1)

    def test_bad_quiet_hours_are_reported(self):
        cfg = json.loads(pathlib.Path(self.cfg_path).read_text(encoding="utf8"))
        for bad in ([23], [8, 8], [23, 24], "night", [True, 8], None):
            cfg["principals"]["muse"]["reports_to_owner"] = {"quiet_hours": bad}
            self.assertTrue(any("quiet_hours" in p for p in engine.validate(cfg)), bad)


if __name__ == "__main__":
    unittest.main()
