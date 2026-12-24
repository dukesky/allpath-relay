"""Tests for relay.notify, the owner's Telegram channel. No network: a fake Telegram stands in for the HTTP layer."""
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import traceback
import unittest
import urllib.error

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from relay import confine, engine, memory, notify  # noqa: E402

TOKEN = "123456789:FAKEtokenFAKEtokenFAKEtoken_-xyz"
OWNER = 5550001
STRANGER = 7770002


class FakeTelegram:
    """Answers the Bot API methods relay.notify uses, from memory. `script[method]` queues failures."""

    def __init__(self, token=TOKEN):
        self.token = token
        self.calls = []
        self.updates = []
        self.sent = []
        self.edited = []
        self.answered = []
        self.script = {}
        self.next_id = 100
        self.next_update = 1

    def __call__(self, url, body, timeout):
        prefix = "https://api.telegram.org/bot%s/" % self.token
        assert url.startswith(prefix), "wrong url shape"
        method = url[len(prefix):]
        params = json.loads(body.decode("utf8"))
        self.calls.append((method, params))
        queued = self.script.get(method) or []
        if queued:
            step = queued.pop(0)
            if step == "network":
                raise urllib.error.URLError("could not reach " + url)
            return step
        if method == "getUpdates":
            res = [u for u in self.updates if u["update_id"] >= params.get("offset", 0)]
            return 200, json.dumps({"ok": True, "result": res}).encode()
        if method == "sendMessage":
            self.next_id += 1
            msg = {"message_id": self.next_id, "chat": {"id": params["chat_id"], "type": "private"},
                   "text": params["text"]}
            if "reply_markup" in params:
                msg["reply_markup"] = params["reply_markup"]
            self.sent.append(dict(params, message_id=self.next_id))
            return 200, json.dumps({"ok": True, "result": msg}).encode()
        if method == "editMessageText":
            self.edited.append(params)
            return 200, json.dumps({"ok": True, "result": {"message_id": params["message_id"]}}).encode()
        if method == "answerCallbackQuery":
            self.answered.append(params)
            return 200, b'{"ok": true, "result": true}'
        return 404, json.dumps({"ok": False, "error_code": 404, "description": "Not Found"}).encode()

    def methods(self):
        return [m for m, _ in self.calls]

    def push_text(self, text, chat=OWNER, user=None, chat_type="private"):
        u = {"update_id": self.next_update, "message": {
            "message_id": 900 + self.next_update, "from": {"id": user if user is not None else chat, "is_bot": False},
            "chat": {"id": chat, "type": chat_type}, "text": text}}
        self.next_update += 1
        self.updates.append(u)
        return u

    def push_press(self, sent, data, chat=OWNER, user=None):
        u = {"update_id": self.next_update, "callback_query": {
            "id": "cq-%d" % self.next_update, "from": {"id": user if user is not None else chat, "is_bot": False},
            "message": {"message_id": sent["message_id"], "chat": {"id": chat, "type": "private"},
                        "text": sent["text"]},
            "data": data}}
        self.next_update += 1
        self.updates.append(u)
        return u


def buttons(sent):
    return [b for row in sent["reply_markup"]["inline_keyboard"] for b in row]


class Clock:
    def __init__(self, t=1_800_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="relay-notify-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        cfg = json.loads((ROOT / "config.example.json").read_text(encoding="utf8"))
        cfg["executors"]["fake"] = {"type": "fake", "tier": "R0"}
        self.cfg_path = os.path.join(self.tmp, "config.json")
        pathlib.Path(self.cfg_path).write_text(json.dumps(cfg), encoding="utf8")
        self.ctx = engine.Ctx(self.cfg_path)
        self.conf = notify.settings(self.cfg_path, self.ctx.cfg)
        self.tg = FakeTelegram()
        self.clock = Clock()
        self.logs = []
        self.n = self.notifier()

    def notifier(self):
        return notify.Notifier(self.ctx, self.conf, TOKEN, http=self.tg, clock=self.clock, sleep=lambda s: None,
                               log=self.logs.append)

    def pair(self):
        code = notify.new_pair_code(self.conf["state_dir"], self.clock)
        self.tg.push_text("/start " + code)
        self.n.inbound(0)
        self.assertIsNotNone(self.n.paired())
        self.tg.sent.clear()
        return code

    def result_task(self, summary="[observed by the worker]\nbranch: none\n---\nI did the thing."):
        t = engine.submit(self.ctx, "owner", "fix the sidecar flag parsing")
        engine.complete(self.ctx, t["task_id"], True, summary, "worker:test")
        return t["task_id"]

    def decision_task(self):
        t = engine.submit(self.ctx, "owner", "publish the sidecar release notes")
        self.assertEqual(t["state"], "waiting_decision")
        return t["task_id"]

    def state(self, tid):
        return self.ctx.conn.execute("SELECT state FROM tasks WHERE id=?", (tid,)).fetchone()["state"]

    def owner_inbox(self):
        return engine.inbox(self.ctx, "owner")


class Pairing(Base):
    def test_nothing_sent_before_pairing(self):
        self.result_task()
        engine.remember(self.ctx, "muse", "short reports please")
        self.tg.push_text("/digest", chat=STRANGER)
        self.n.outbound()
        self.n.inbound(0)
        self.assertEqual(self.tg.sent, [])
        self.assertNotIn("sendMessage", self.tg.methods())
        self.assertEqual(len(self.owner_inbox()), 1)

    def test_wrong_code_then_right_code_then_second_start_ignored(self):
        code = notify.new_pair_code(self.conf["state_dir"], self.clock)
        self.assertTrue(6 <= len(code) <= 8)
        self.tg.push_text("/start WRONG123", chat=STRANGER)
        self.n.inbound(0)
        self.assertIsNone(self.n.paired())
        self.assertEqual(self.tg.sent, [])
        self.tg.push_text("/start " + code.lower())
        self.n.inbound(0)
        self.assertEqual(self.n.paired(), {"chat_id": OWNER, "user_id": OWNER})
        self.assertEqual(len(self.tg.sent), 1)
        self.assertIn("配对成功", self.tg.sent[0]["text"])
        self.tg.push_text("/start " + code, chat=STRANGER)
        self.n.inbound(0)
        self.assertEqual(self.n.paired()["chat_id"], OWNER)
        self.assertEqual([s["chat_id"] for s in self.tg.sent], [OWNER])

    def test_code_expires_after_ten_minutes(self):
        code = notify.new_pair_code(self.conf["state_dir"], self.clock)
        self.clock.t += 601
        self.tg.push_text("/start " + code)
        self.n.inbound(0)
        self.assertIsNone(self.n.paired())

    def test_too_many_wrong_codes_clear_the_code(self):
        code = notify.new_pair_code(self.conf["state_dir"], self.clock)
        for i in range(5):
            self.tg.push_text("/start BAD%05d" % i, chat=STRANGER)
        self.tg.push_text("/start " + code)
        self.n.inbound(0)
        self.assertIsNone(self.n.paired())

    def test_group_chat_cannot_pair(self):
        code = notify.new_pair_code(self.conf["state_dir"], self.clock)
        self.tg.push_text("/start " + code, chat=-100123, user=OWNER, chat_type="group")
        self.n.inbound(0)
        self.assertIsNone(self.n.paired())

    def test_offset_is_kept_across_restarts(self):
        self.pair()
        self.tg.push_text("/help")
        self.n.inbound(0)
        self.assertEqual(len(self.tg.sent), 1)
        again = self.notifier()
        again.inbound(0)
        self.assertEqual(len(self.tg.sent), 1)
        self.assertEqual(self.tg.calls[-1][1]["offset"], self.tg.next_update)

    def test_unpaired_chats_are_ignored_and_counted(self):
        self.pair()
        self.tg.push_text("/digest", chat=STRANGER)
        self.tg.push_text("/pause", chat=OWNER, user=STRANGER)
        self.n.inbound(0)
        self.assertEqual(self.tg.sent, [])
        self.assertFalse(engine.digest(self.ctx, "owner")["paused"])
        self.assertTrue(any("ignored" in line and "2" in line for line in self.logs))


class Outbound(Base):
    def test_result_is_sent_then_acked(self):
        long_tail = "x" * 2000
        tid = self.result_task("[observed by the worker]\nbranch: relay/t\n---\nExecutor says done. " + long_tail)
        self.n.outbound()  # not paired yet
        self.assertEqual(len(self.owner_inbox()), 1)
        self.pair()
        self.n.outbound()
        self.assertEqual(len(self.tg.sent), 1)
        text = self.tg.sent[0]["text"]
        for want in (tid, "sidecar", "claude", "reported", "[observed by the worker]", "branch: relay/t"):
            self.assertIn(want, text)
        self.assertLess(text.count("x"), 700)
        self.assertEqual(self.owner_inbox(), [])

    def test_failed_send_stays_unacked_and_is_retried(self):
        self.result_task()
        self.pair()
        self.tg.script["sendMessage"] = ["network"]
        self.n.outbound()
        self.assertEqual(len(self.owner_inbox()), 1)
        self.assertEqual(self.tg.sent, [])
        self.clock.t += 600
        self.n.outbound()
        self.assertEqual(len(self.tg.sent), 1)
        self.assertEqual(self.owner_inbox(), [])

    def test_network_outage_never_drops_a_message(self):
        self.result_task()
        self.pair()
        self.tg.script["sendMessage"] = ["network"] * 12
        for _ in range(12):
            self.clock.t += 600
            self.n.outbound()
        self.assertEqual(len(self.owner_inbox()), 1)
        self.clock.t += 600
        self.n.outbound()
        self.assertEqual(self.owner_inbox(), [])

    def test_429_retry_after_is_respected(self):
        self.result_task()
        self.pair()
        limited = json.dumps({"ok": False, "error_code": 429, "description": "Too Many Requests: retry after 30",
                              "parameters": {"retry_after": 30}}).encode()
        self.tg.script["sendMessage"] = [(429, limited)]
        self.n.outbound()
        self.assertEqual(len(self.owner_inbox()), 1)
        self.clock.t += 10
        before = self.tg.methods().count("sendMessage")
        self.n.outbound()
        self.assertEqual(self.tg.methods().count("sendMessage"), before)
        self.clock.t += 21
        self.n.outbound()
        self.assertEqual(len(self.tg.sent), 1)
        self.assertEqual(self.owner_inbox(), [])

    def test_a_message_rejected_five_times_is_acked_and_does_not_block(self):
        self.result_task()
        self.result_task()
        self.pair()
        bad = json.dumps({"ok": False, "error_code": 400, "description": "Bad Request: something"}).encode()
        first = self.owner_inbox()[0]["message_id"]
        for i in range(5):
            # the first message fails each pass; the one behind it is sent on the first pass anyway
            self.tg.script["sendMessage"] = [(400, bad)]
            self.n.outbound()
            self.clock.t += 60
            ids = [m["message_id"] for m in self.owner_inbox()]
            self.assertEqual(ids, [first] if i < 4 else [])
        self.assertEqual(len(self.tg.sent), 1)
        self.assertTrue(any("gave up" in line and first in line for line in self.logs))

    def test_agent_text_arrives_as_plain_text(self):
        evil = ("**bold** <b>html</b> [click here](http://evil.example/x) `code` _it_ "
                "\u202eexe.txt \u200bzero <a href='http://evil.example'>bank</a>")
        self.result_task(evil)
        self.pair()
        self.n.outbound()
        sent = self.tg.sent[0]
        self.assertNotIn("parse_mode", sent)
        self.assertEqual(sent["link_preview_options"], {"is_disabled": True})
        self.assertIn("[click here](http://evil.example/x)", sent["text"])
        self.assertIn("<a href='http://evil.example'>bank</a>", sent["text"])
        self.assertNotIn("\u202e", sent["text"])
        self.assertNotIn("\u200b", sent["text"])
        self.assertNotIn("entities", sent)

    def test_restricted_attempt_and_unknown_kinds(self):
        t = engine.submit(self.ctx, "muse", "update the home ledger numbers")
        self.assertEqual(t["state"], "unfiled")
        from relay import store
        store.message(self.ctx.conn, "owner", "t-00000000", "something_new", x=1)
        self.pair()
        self.n.outbound()
        texts = [s["text"] for s in self.tg.sent]
        self.assertEqual(len(texts), 2)
        self.assertIn("muse", texts[0])
        self.assertIn(t["task_id"], texts[0])
        self.assertIn("something_new", texts[1])
        self.assertIn("t-00000000", texts[1])
        self.assertEqual(self.owner_inbox(), [])


class Handoff(Base):
    def test_handoff_is_announced_once_and_left_in_the_inbox(self):
        t = engine.submit(self.ctx, "owner", "research kv cache eviction papers")  # routes to the hand-off executor
        engine.tick(self.ctx)
        self.assertEqual(self.state(t["task_id"]), "handoff")
        self.pair()
        self.n.outbound()
        self.n.outbound()
        cards = [s for s in self.tg.sent if "交接" in s["text"]]
        self.assertEqual(len(cards), 1)
        self.assertIn("research kv cache eviction papers", cards[0]["text"])
        self.assertEqual([m["kind"] for m in self.owner_inbox()], ["handoff"])
        engine.ack(self.ctx, "owner", [self.owner_inbox()[0]["message_id"]])
        self.n.outbound()
        self.assertEqual(self.n.state["noticed"], [])


class Restricted(Base):
    def test_restricted_project_text_never_goes_to_telegram(self):
        t = engine.submit(self.ctx, "owner", "update the home ledger numbers quietly")
        self.assertEqual(t["state"], "waiting_decision")
        mid = memory.propose(self.ctx.conn, self.ctx.vault, "fact", "project:homeledger", "secret title",
                             "secret body 4321", source="owner")
        self.pair()
        self.n.outbound()
        engine.complete(self.ctx, t["task_id"], True, "the balance is 1234", "worker:test")
        self.n.outbound()
        self.tg.push_text("/status " + t["task_id"])
        self.n.inbound(0)
        sent = "\n".join(s["text"] for s in self.tg.sent)
        for secret in ("quietly", "1234", "secret title", "secret body"):
            self.assertNotIn(secret, sent)
        self.assertIn(t["task_id"], sent)
        self.assertIn(mid, sent)
        decision = [s for s in self.tg.sent if "需要你决定" in s["text"]][0]
        self.assertIn("reply_markup", decision)  # approving needs no text, only the ids
        card = [s for s in self.tg.sent if mid in s["text"]][0]
        self.assertNotIn("reply_markup", card)  # confirming something unseen is not offered


class Choice(Base):
    """D50: a question an executor stopped to ask."""

    def ask(self, text, approve=False):
        t = engine.submit(self.ctx, "owner", text)
        if approve:
            q = self.ctx.conn.execute("SELECT id FROM questions WHERE state='open'").fetchone()["id"]
            engine.answer(self.ctx, "owner", q, "approve")
        engine.ask_owner(self.ctx, engine._task(self.ctx, t["task_id"]), "worker:test", json.dumps({
            "summary": "s", "decision": {"question": "Which QNAME?", "context": "CONTEXT-1", "recommend": "OPT-B",
                                         "options": [{"name": "OPT-A", "means": "m1"}, {"name": "OPT-B", "means": "m2"}]}}))
        self.pair()
        self.n.outbound()
        return t["task_id"]

    def test_it_is_shown_with_its_background_and_answered_by_a_button(self):
        tid = self.ask("fix the sidecar flag parsing")
        card = [s for s in self.tg.sent if "Which QNAME" in s["text"]][0]
        self.assertIn("CONTEXT-1", card["text"])
        self.assertEqual([b["text"] for b in buttons(card)], ["OPT-A", "OPT-B"])
        self.tg.push_press(card, buttons(card)[1]["callback_data"])
        self.n.inbound(0)
        self.assertEqual(engine.choices(self.ctx, [tid])[0]["answer"], "OPT-B")

    def test_in_a_restricted_project_none_of_it_leaves(self):
        self.ask("update the home ledger numbers", approve=True)
        self.tg.push_text("/digest")
        self.n.inbound(0)
        sent = json.dumps(self.tg.sent, ensure_ascii=False)
        for secret in ("QNAME", "CONTEXT-1", "OPT-A"):
            self.assertNotIn(secret, sent)

    def test_the_record_of_a_choice_the_assistant_passed_on_reads_properly(self):
        text = self.n.render_relayed({"kind": "relayed_decision", "relayed_by": "muse", "answer": "OPT-B",
                                      "task_id": "t-1", "project": "sidecar", "owner_words": "第二个"})
        self.assertIn("转达了你对任务 t-1 的选择：OPT-B", text)


ZH = {"approve": "批准", "reject": "拒绝"}


class Decisions(Base):
    def setUp(self):
        super().setUp()
        self.tid = self.decision_task()
        self.pair()
        self.n.outbound()
        self.card = [s for s in self.tg.sent if "reply_markup" in s][0]

    def press(self, label, chat=OWNER, user=None, data=None):
        b = [b for b in buttons(self.card) if b["text"] == ZH.get(label, label)][0]
        self.tg.push_press(self.card, data or b["callback_data"], chat=chat, user=user)
        self.n.inbound(0)
        return b

    def test_question_becomes_buttons(self):
        labels = [b["text"] for b in buttons(self.card)]
        self.assertEqual(labels, ["批准", "拒绝"])
        self.assertIn("要让 publish 在 sidecar 上开始吗？原因：级别 R2 超过了不经你同意就能开始的上限（R1）。",
                      self.card["text"])
        for b in buttons(self.card):
            self.assertLessEqual(len(b["callback_data"].encode()), 64)
        self.assertIn("publish", self.card["text"])
        self.assertIn("publish the sidecar release notes", self.card["text"])
        self.assertEqual(self.owner_inbox(), [])

    def test_approve_from_paired_chat(self):
        self.press("approve")
        self.assertEqual(self.state(self.tid), "ready")
        self.assertEqual(len(self.tg.answered), 1)
        self.assertEqual(len(self.tg.edited), 1)
        self.assertIn("已回答 批准", self.tg.edited[0]["text"])
        self.assertEqual(self.tg.edited[0]["message_id"], self.card["message_id"])
        self.assertNotIn("reply_markup", self.tg.edited[0])

    def test_reject(self):
        self.press("reject")
        self.assertEqual(self.state(self.tid), "cancelled")

    def test_other_chat_or_user_does_nothing(self):
        self.press("approve", chat=STRANGER)
        self.press("approve", chat=OWNER, user=STRANGER)
        self.assertEqual(self.state(self.tid), "waiting_decision")
        self.assertEqual(self.tg.answered, [])
        self.assertEqual(self.tg.edited, [])

    def test_tampered_signature_does_nothing(self):
        b = [b for b in buttons(self.card) if b["text"] == "批准"][0]
        kind, arg, qid, mac = b["callback_data"].split("|")
        flipped = ("A" if mac[0] != "A" else "B") + mac[1:]
        self.press("approve", data="|".join([kind, arg, qid, flipped]))
        self.press("approve", data="|".join([kind, arg, qid]))
        self.press("approve", data="q|0|q-deadbeef|" + mac)
        self.assertEqual(self.state(self.tid), "waiting_decision")
        self.assertEqual(self.tg.edited, [])

    def test_replay_after_answer_does_nothing(self):
        self.press("approve")
        self.press("reject")
        self.press("approve")
        self.assertEqual(self.state(self.tid), "ready")
        q = self.ctx.conn.execute("SELECT * FROM questions WHERE task_id=?", (self.tid,)).fetchone()
        self.assertEqual((q["state"], q["answer"]), ("answered", "approve"))
        n = self.ctx.conn.execute("SELECT COUNT(*) c FROM events WHERE kind='answered'").fetchone()["c"]
        self.assertEqual(n, 1)

    def test_answered_on_the_command_line_first(self):
        qid = self.ctx.conn.execute("SELECT id FROM questions WHERE task_id=?", (self.tid,)).fetchone()["id"]
        engine.answer(self.ctx, "owner", qid, "reject")
        self.press("approve")
        self.assertEqual(self.state(self.tid), "cancelled")


class Clarify(Base):
    def test_clarify_question_answers_with_a_project(self):
        t = engine.submit(self.ctx, "owner", "tidy up the notes please")
        self.assertEqual(t["state"], "needs_clarify")
        self.pair()
        self.n.outbound()
        card = self.tg.sent[0]
        b = [b for b in buttons(card) if b["text"] == "sidecar"][0]
        self.tg.push_press(card, b["callback_data"])
        self.n.inbound(0)
        row = self.ctx.conn.execute("SELECT project FROM tasks WHERE id=?", (t["task_id"],)).fetchone()
        self.assertEqual(row["project"], "sidecar")


class Memory(Base):
    def test_proposal_announced_once_confirm_and_retire(self):
        a = engine.remember(self.ctx, "muse", "prefer short reports *bold*")["id"]
        b = engine.remember(self.ctx, "muse", "use the staging bucket")["id"]
        self.pair()
        self.n.outbound()
        self.n.outbound()
        cards = {re.search(r"\bp-[0-9a-f]+", s["text"]).group(0): s for s in self.tg.sent}
        self.assertEqual(sorted(cards), sorted([a, b]))
        self.assertIn("relayed:muse", cards[a]["text"])
        self.assertIn("prefer short reports *bold*", cards[a]["text"])
        conf = [x for x in buttons(cards[a]) if x["text"] == "确认"][0]
        self.tg.push_press(cards[a], conf["callback_data"])
        ret = [x for x in buttons(cards[b]) if x["text"] == "作废"][0]
        self.tg.push_press(cards[b], ret["callback_data"])
        self.n.inbound(0)
        status = lambda mid: self.ctx.conn.execute("SELECT status FROM mem_items WHERE id=?", (mid,)).fetchone()[0]
        self.assertEqual((status(a), status(b)), ("active", "retired"))
        # replay: confirming the retired one does nothing
        conf_b = [x for x in buttons(cards[b]) if x["text"] == "确认"][0]
        self.tg.push_press(cards[b], conf_b["callback_data"])
        self.n.inbound(0)
        self.assertEqual(status(b), "retired")
        self.n.outbound()
        self.assertEqual(len([s for s in self.tg.sent if s.get("reply_markup")]), 2)


class Commands(Base):
    def test_status_and_digest(self):
        tid = self.result_task()
        self.decision_task()
        self.pair()
        self.n.outbound()
        self.tg.sent.clear()
        self.tg.push_text("/status " + tid)
        self.tg.push_text("/status t-nothere")
        self.tg.push_text("/digest@relay_test_bot")
        self.n.inbound(0)
        status, missing, digest = [s["text"] for s in self.tg.sent]
        self.assertIn(tid, status)
        self.assertIn("I did the thing.", status)
        self.assertIn("没有这个任务", missing)
        self.assertIn("等你处理：1", digest)
        self.assertIn("要让 publish 在 sidecar 上开始吗", digest)
        self.assertIn(tid, digest)

    def test_pause_resume_help(self):
        self.pair()
        self.tg.push_text("/pause")
        self.n.inbound(0)
        self.assertTrue(engine.digest(self.ctx, "owner")["paused"])
        self.tg.push_text("/resume")
        self.tg.push_text("/help")
        self.tg.push_text("please start a new task for me")
        self.n.inbound(0)
        self.assertFalse(engine.digest(self.ctx, "owner")["paused"])
        texts = [s["text"] for s in self.tg.sent]
        self.assertIn("Muse", texts[2])
        self.assertIn("Muse", texts[3])
        self.assertEqual(self.ctx.conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0], 0)

    def test_bad_update_does_not_stop_the_loop(self):
        self.pair()
        self.tg.updates.append({"update_id": self.tg.next_update, "message": {"chat": "nonsense"}})
        self.tg.next_update += 1
        self.tg.updates.append({"update_id": self.tg.next_update, "callback_query": {"data": None}})
        self.tg.next_update += 1
        self.tg.push_text("/help")
        self.n.inbound(0)
        self.assertEqual(len(self.tg.sent), 1)


class Token(Base):
    def write_token(self, mode):
        path = self.conf["token_file"]
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            fh.write(TOKEN + "\n")
        os.chmod(path, mode)
        return path

    def test_token_never_in_logs_or_errors(self):
        self.pair()
        self.result_task()
        echo = json.dumps({"ok": False, "error_code": 401,
                           "description": "Unauthorized for /bot%s/sendMessage" % TOKEN}).encode()
        self.tg.script["sendMessage"] = ["network", (500, b"<html>oops " + TOKEN.encode() + b"</html>"), (401, echo)]
        self.tg.script["getUpdates"] = ["network"]
        for _ in range(3):
            self.clock.t += 600
            self.n.outbound()
        errors = []
        for method in ("getUpdates", "sendMessage"):
            self.tg.script[method] = ["network"]
            try:
                self.n.api(method, {})
            except notify.NotifyError as exc:
                errors.append(exc)
        self.assertEqual(len(errors), 2)
        for exc in errors:
            text = str(exc) + repr(exc) + "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
            self.assertNotIn(TOKEN, text)
            self.assertIsNone(exc.__context__)
            self.assertIsNone(exc.__cause__)
        self.assertNotIn(TOKEN, repr(self.n))
        self.assertTrue(self.logs)
        for line in self.logs:
            self.assertNotIn(TOKEN, line)
            self.assertNotIn(TOKEN.split(":")[1], line)

    def test_token_file_mode_644_refuses_to_start(self):
        path = self.write_token(0o644)
        with self.assertRaises(notify.NotifyError) as cm:
            notify.load_token(path)
        self.assertIn("600", str(cm.exception))
        self.assertNotIn(TOKEN, str(cm.exception))
        err = io.StringIO()
        code = notify.main(["run", "--config", self.cfg_path], http=self.tg, stderr=err)
        self.assertEqual(code, 2)
        self.assertEqual(self.tg.calls, [])
        self.assertNotIn(TOKEN, err.getvalue())

    def test_token_file_missing_refuses(self):
        with self.assertRaises(notify.NotifyError):
            notify.load_token(self.conf["token_file"])

    def test_token_file_600_is_read(self):
        path = self.write_token(0o600)
        self.assertEqual(notify.load_token(path), TOKEN)
        err, out = io.StringIO(), io.StringIO()
        self.assertEqual(notify.main(["check", "--config", self.cfg_path], stdout=out, stderr=err), 0)
        self.assertNotIn(TOKEN, out.getvalue() + err.getvalue())

    def test_pair_command_prints_a_code(self):
        out = io.StringIO()
        self.assertEqual(notify.main(["pair", "--config", self.cfg_path], stdout=out), 0)
        code = [w for w in out.getvalue().split() if w.startswith("/start")]
        self.assertTrue(code)
        pending = json.loads(pathlib.Path(self.conf["state_dir"], "pair.json").read_text())
        self.assertNotIn(out.getvalue().split("/start ")[1].split()[0], json.dumps(pending))
        self.assertEqual(os.stat(os.path.join(self.conf["state_dir"], "pair.json")).st_mode & 0o777, 0o600)


@unittest.skipUnless(confine.can_apply(), "needs the macOS sandbox, and not to be inside one already")
class Profile(unittest.TestCase):
    """The notifier's sandbox profile: data folder writable, token file not, nothing else readable, no loopback."""

    def test_profile_confines(self):
        tmp = os.path.realpath(tempfile.mkdtemp(prefix="relay-notify-sb-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        app, data, other = (os.path.join(tmp, d) for d in ("app", "data", "other"))
        for d in (app, data, other, os.path.join(data, "notify")):
            os.makedirs(d)
        token = os.path.join(data, "notify", "telegram-token")
        pathlib.Path(token).write_text("t")
        pathlib.Path(other, "secret").write_text("s")
        probe = (
            "import os, socket, sys\n"
            "app, data, other, token = sys.argv[1:5]\n"
            "def can(f):\n"
            "    try:\n        f(); return 'yes'\n    except Exception:\n        return 'no'\n"
            "out = {}\n"
            "out['write_data'] = can(lambda: open(os.path.join(data, 'x'), 'w').write('1'))\n"
            "out['read_token'] = can(lambda: open(token).read())\n"
            "out['write_token'] = can(lambda: open(token, 'a').write('1'))\n"
            "out['read_other'] = can(lambda: open(os.path.join(other, 'secret')).read())\n"
            "out['write_other'] = can(lambda: open(os.path.join(other, 'y'), 'w').write('1'))\n"
            "out['loopback'] = can(lambda: socket.create_connection(('127.0.0.1', 443), timeout=2))\n"
            "out['exec'] = can(lambda: os.execv('/bin/echo', ['echo']))\n"
            "print(' '.join(k + '=' + v for k, v in sorted(out.items())))\n")
        script = os.path.join(app, "probe.py")
        pathlib.Path(script).write_text(probe)
        profile = str(ROOT / "deploy" / "notify.sb")
        # the real interpreter behind /usr/bin/python3: on a machine with full Xcode the shim wants xcodebuild
        python = subprocess.run(["/usr/bin/python3", "-c", "import sys; print(sys.executable)"], capture_output=True,
                                text=True, timeout=60).stdout.strip()
        p = subprocess.run(["/usr/bin/sandbox-exec", "-f", profile, "-D", "APP=" + app, "-D", "DATA=" + data,
                            "-D", "TOKEN=" + token, python, "-I", "-B", script, app, data, other, token],
                           capture_output=True, text=True, timeout=60, env={"PATH": "/usr/bin:/bin", "HOME": data,
                                                                            "TMPDIR": data})
        self.assertEqual(p.returncode, 0, p.stderr[-500:])
        self.assertEqual(p.stdout.split(), ["exec=no", "loopback=no", "read_other=no", "read_token=yes",
                                            "write_data=yes", "write_other=no", "write_token=no"])


if __name__ == "__main__":
    unittest.main()
