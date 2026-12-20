"""An assistant passing on the owner's decisions and memory confirmations, with limits, and the audit-only push."""
import json
import os
import pathlib
import shutil
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from relay import engine, gate, memory, notify  # noqa: E402
from tests.test_notify import TOKEN, Clock, FakeTelegram  # noqa: E402


class Base(unittest.TestCase):
    relay = {"max_tier": "R2"}

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="relay-relayed-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        cfg = json.loads((ROOT / "config.example.json").read_text(encoding="utf8"))
        cfg["executors"]["deploy"] = {"type": "handoff", "tier": "R3"}
        cfg["routes"].append({"when_any": ["deploy to production"], "executor": "deploy"})
        if self.relay is not None:
            cfg["principals"]["muse"]["relay_owner_decisions"] = self.relay
        self.cfg_path = os.path.join(self.tmp, "config.json")
        pathlib.Path(self.cfg_path).write_text(json.dumps(cfg), encoding="utf8")
        self.ctx = engine.Ctx(self.cfg_path)

    def decision(self, text="publish the sidecar release notes", principal="muse"):
        t = engine.submit(self.ctx, principal, text)
        self.assertEqual(t["state"], "waiting_decision")
        q = self.ctx.conn.execute("SELECT id FROM questions WHERE task_id=? AND state='open'",
                                  (t["task_id"],)).fetchone()
        return t["task_id"], q["id"]

    def task(self, tid):
        return self.ctx.conn.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()

    def events(self, kind):
        return [json.loads(r["data"]) for r in self.ctx.conn.execute(
            "SELECT data FROM events WHERE kind=? ORDER BY seq", (kind,))]

    def owner_msgs(self, kind):
        return [m for m in engine.inbox(self.ctx, "owner") if m["kind"] == kind]


class RelayedDecision(Base):
    def test_approve_with_owner_words(self):
        tid, qid = self.decision()
        res = engine.answer(self.ctx, "muse", qid, "approve", owner_words="批准，发吧")
        self.assertEqual(res["state"], "ready")
        q = self.ctx.conn.execute("SELECT answered_by FROM questions WHERE id=?", (qid,)).fetchone()
        self.assertEqual(q["answered_by"], "owner via muse")
        ev = self.events("answered")[-1]
        self.assertEqual((ev["relayed_by"], ev["owner_words"]), ("muse", "批准，发吧"))
        rec = self.owner_msgs("relayed_decision")
        self.assertEqual(len(rec), 1)
        self.assertEqual((rec[0]["answer"], rec[0]["owner_words"], rec[0]["tier"]), ("approve", "批准，发吧", "R2"))
        mem = self.ctx.conn.execute("SELECT source FROM mem_items WHERE type='decision'").fetchone()
        self.assertEqual(mem["source"], "owner-decision-via-muse")

    def test_reject_cancels(self):
        tid, qid = self.decision()
        engine.answer(self.ctx, "muse", qid, "reject", owner_words="不要发")
        self.assertEqual(self.task(tid)["state"], "cancelled")

    def test_owner_words_required(self):
        tid, qid = self.decision()
        for words in (None, "", "   ", "x" * (engine.MAX_OWNER_WORDS + 1)):
            with self.assertRaises(engine.Refused):
                engine.answer(self.ctx, "muse", qid, "approve", owner_words=words)
        self.assertEqual(self.task(tid)["state"], "waiting_decision")

    def test_r3_never_through_the_assistant(self):
        tid, qid = self.decision("deploy to production on sidecar")
        self.assertEqual(self.task(tid)["tier"], "R3")
        with self.assertRaises(engine.Refused) as cm:
            engine.answer(self.ctx, "muse", qid, "approve", owner_words="批准")
        self.assertIn("command line", str(cm.exception))
        self.assertEqual(engine.answer(self.ctx, "owner", qid, "approve")["state"], "ready")

    def test_project_the_assistant_cannot_see(self):
        tid, qid = self.decision("publish the homeledger release notes", principal="owner")
        with self.assertRaises(engine.Refused):
            engine.answer(self.ctx, "muse", qid, "approve", owner_words="批准")

    def test_digest_tells_the_assistant_how(self):
        tid, qid = self.decision()
        d = engine.digest(self.ctx, "muse")
        w = [x for x in d["waiting_on_you"] if x["question_id"] == qid][0]
        self.assertIn("owner's own words", w["answer"])
        self.assertEqual(w["request_quoted"], "publish the sidecar release notes")


class NotConfigured(Base):
    relay = None

    def test_old_behaviour(self):
        tid, qid = self.decision()
        with self.assertRaises(engine.Refused):
            engine.answer(self.ctx, "muse", qid, "approve", owner_words="批准")
        mid = engine.remember(self.ctx, "muse", "short reports")["id"]
        with self.assertRaises(engine.Refused):
            engine.mem_decide(self.ctx, "muse", mid, "confirm", owner_words="确认")
        d = engine.digest(self.ctx, "muse")
        self.assertNotIn("memory_proposed", d)
        self.assertIn("command line", [x for x in d["waiting_on_you"] if x["question_id"] == qid][0]["answer"])


class CeilingHolds(Base):
    relay = {"max_tier": "R3"}

    def test_config_cannot_raise_it_past_r2(self):
        self.assertEqual(engine.relay_limit(self.ctx.cfg, "muse"), "R2")
        tid, qid = self.decision("deploy to production on sidecar")
        with self.assertRaises(engine.Refused):
            engine.answer(self.ctx, "muse", qid, "approve", owner_words="批准")


class RelayedMemory(Base):
    def test_confirm_and_retire(self):
        a = engine.remember(self.ctx, "muse", "short reports", project="sidecar")["id"]
        b = engine.remember(self.ctx, "muse", "use the staging bucket")["id"]
        d = engine.digest(self.ctx, "muse")
        self.assertEqual(sorted(m["id"] for m in d["memory_proposed"]), sorted([a, b]))
        engine.mem_decide(self.ctx, "muse", a, "confirm", owner_words="对，记住")
        engine.mem_decide(self.ctx, "muse", b, "retire", owner_words="这条不要")
        st = lambda i: self.ctx.conn.execute("SELECT status FROM mem_items WHERE id=?", (i,)).fetchone()[0]
        self.assertEqual((st(a), st(b)), ("active", "retired"))
        ev = self.events("memory_status")
        self.assertEqual([(e["relayed_by"], e["owner_words"]) for e in ev], [("muse", "对，记住"), ("muse", "这条不要")])
        self.assertEqual(len(self.owner_msgs("relayed_memory")), 2)
        with self.assertRaises(engine.Refused):  # already decided
            engine.mem_decide(self.ctx, "muse", a, "retire", owner_words="作废")

    def test_items_that_steer_stay_with_the_owner(self):
        mid = memory.propose(self.ctx.conn, self.ctx.vault, "rule", "global", "route kv", "kv goes to kvlab",
                             source="owner", keywords=["kv"], effect={"project": "kvlab"}, actor="owner")
        with self.assertRaises(engine.Refused) as cm:
            engine.mem_decide(self.ctx, "muse", mid, "confirm", owner_words="确认")
        self.assertIn("command line", str(cm.exception))

    def test_needs_words_and_a_known_decision(self):
        mid = engine.remember(self.ctx, "muse", "short reports")["id"]
        with self.assertRaises(engine.Refused):
            engine.mem_decide(self.ctx, "muse", mid, "confirm", owner_words="")
        with self.assertRaises(engine.Refused):
            engine.mem_decide(self.ctx, "muse", mid, "activate", owner_words="确认")
        with self.assertRaises(engine.Refused):
            engine.mem_decide(self.ctx, "worker", mid, "confirm", owner_words="确认")

    def test_scope_the_assistant_cannot_see(self):
        mid = memory.propose(self.ctx.conn, self.ctx.vault, "fact", "project:homeledger", "x", "x", source="owner",
                             actor="owner")
        with self.assertRaises(engine.Refused):
            engine.mem_decide(self.ctx, "muse", mid, "confirm", owner_words="确认")


class Gate(Base):
    def test_verbs_through_the_gate(self):
        tid, qid = self.decision()
        r = gate.handle("muse", self.cfg_path, "answer %s approve --owner-words '批准，发吧'" % qid)
        self.assertTrue(r["ok"], r)
        mid = engine.remember(self.ctx, "muse", "short reports")["id"]
        r = gate.handle("muse", self.cfg_path, "mem-decide %s confirm --owner-words '对'" % mid)
        self.assertTrue(r["ok"], r)
        r = gate.handle("muse", self.cfg_path, "mem-decide %s confirm" % mid)
        self.assertFalse(r["ok"])
        r = gate.handle("worker", self.cfg_path, "mem-decide %s confirm --owner-words x" % mid)
        self.assertFalse(r["ok"])


class AuditPush(Base):
    def notifier(self, push):
        conf = dict(notify.settings(self.cfg_path, self.ctx.cfg), push=push)
        tg = FakeTelegram()
        n = notify.Notifier(self.ctx, conf, TOKEN, http=tg, clock=Clock(), sleep=lambda s: None, log=lambda l: None)
        code = notify.new_pair_code(conf["state_dir"], n.clock)
        tg.push_text("/start " + code)
        n.inbound(0)
        tg.sent.clear()
        return n, tg

    def test_audit_sends_only_records(self):
        n, tg = self.notifier("audit")
        engine.remember(self.ctx, "muse", "short reports")
        tid, qid = self.decision()  # a question for the owner: the assistant tells him, nothing sent here
        n.outbound()
        self.assertEqual(tg.sent, [])
        self.assertEqual(engine.inbox(self.ctx, "owner"), [])  # acked quietly
        engine.answer(self.ctx, "muse", qid, "approve", owner_words="批准，发吧")
        n.outbound()
        self.assertEqual(len(tg.sent), 1)
        text = tg.sent[0]["text"]
        self.assertIn("muse 代你批准了任务 " + tid, text)
        self.assertIn("> 批准，发吧", text)
        self.assertIn("/pause", text)
        self.assertNotIn("reply_markup", tg.sent[0])

    def test_all_still_sends_everything(self):
        n, tg = self.notifier("all")
        self.decision()
        engine.remember(self.ctx, "muse", "short reports")
        n.outbound()
        self.assertEqual(len(tg.sent), 2)

    def test_unknown_mode_means_all(self):
        cfg = json.loads(pathlib.Path(self.cfg_path).read_text())
        cfg["notify"] = {"push": "silent"}
        self.assertEqual(notify.settings(self.cfg_path, cfg)["push"], "all")


if __name__ == "__main__":
    unittest.main()
