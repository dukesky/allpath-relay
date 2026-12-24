"""relay's own Telegram bot: the owner's channel for results, decisions and memory confirmations.

One small long-running process on the control host. It acts as principal `owner` against relay's own config and
database (the same engine calls as the owner's command line), sends what lands in the owner's inbox, and takes the
owner's answers back from buttons. It never calls `tick` and never starts any program. Approvals happen here or on
the command line, never through the assistant.

Commands (python -m relay.notify <command> --config CONFIG)
  run      the loop; launchd starts it inside deploy/notify.sb (network to port 443 and DNS, relay's folders only)
  pair     prints a one-time code, valid 10 minutes; send "/start CODE" to the bot from the owner's private chat
  unpair   forgets the paired chat; nothing is sent until the next pairing
  check    prints the resolved paths and whether the token file is acceptable; no network

Config, under "notify" in relay's config (all optional; relative paths are relative to the config file's folder):
  token_file          default <data>/notify/telegram-token, where <data> is the folder above the database's folder.
                      Must be a regular file owned by this user with mode 600 (or 400), else `run` refuses to start.
  state_dir           default <data>/notify: offset, pairing, the callback key, announced memory ids (mode 700)
  poll_seconds        how often the owner's inbox is read; default 15
  long_poll_seconds   getUpdates timeout; default 20
  max_failures        a message Telegram rejects this many times is acked with a log line; default 5
  max_sends_per_pass  default 20

Restricted projects (config "restricted": true): only ids, states, labels and relay's own question go to Telegram,
never a request, a report or a memory item's text; a restricted memory item gets no buttons (confirm it on the
command line, where it can be read). Everything else is sent to Telegram's servers, as docs/SECURITY.md accepts.

What it sends (plain text, never parse_mode, link previews off, control and format characters removed, so nothing
an agent wrote can format the message or disguise a link): results with the task's project, executor, state, label
and the first 600 characters of the report (which begins with what the worker observed); questions with their
options as buttons; restricted attempts; hand-off cards in short (announced once and left unacked, so the whole
card is still in `relay inbox`); any other inbox kind as kind and task id; memory items newly `proposed`
with Confirm / Retire buttons. Text from agents is always under a heading that says whose account it is.

What it accepts: only updates whose chat id AND sender id are the paired ones (pairing needs a private chat);
everything else is dropped without a reply and counted in the log. Buttons carry "<kind>|<arg>|<id>|<mac>", where
mac is an HMAC-SHA256 (key generated once in the state dir) over kind, arg, id and the paired chat id, cut to 16
base64url characters so the whole fits in callback_data's 64 bytes. A forged or altered button does nothing; a
replayed one does nothing because the question must still be open and the memory item still `proposed`.
Commands: /digest, /status <task id>, /pause, /resume, /help. New tasks are not taken here.

Failures: network down -> messages stay unacked, retried with backoff (never counted against a message); 429 ->
nothing is sent until retry_after has passed; any other rejection counts against that message, and after
max_failures it is acked with a log line so one bad message cannot block the queue. One bad update is logged by
type and skipped. The token is read from its file only, never logged, never in argv, never in an error: the URL
holds it, so HTTP failures are reported by exception type or status code only.

Telegram Bot API used (https://core.telegram.org/bots/api): POST https://api.telegram.org/bot<token>/<method> with
a JSON body; responses {"ok", "result"} or {"ok": false, "error_code", "description", "parameters": {"retry_after"}}.
Methods: getUpdates (offset = highest update_id + 1 confirms earlier updates; timeout for long polling;
allowed_updates; fails while a webhook is set), sendMessage (chat_id, text of 1-4096 characters,
link_preview_options {"is_disabled": true}, reply_markup {"inline_keyboard": [[{"text", "callback_data"}]]} with
callback_data of 1-64 bytes), editMessageText (chat_id, message_id, text), answerCallbackQuery
(callback_query_id, text of 0-200 characters). Update fields used: update_id, message {message_id, from.id,
chat.id, chat.type, text}, callback_query {id, from.id, message.message_id, message.chat.id, message.text, data}.
"""
from __future__ import annotations

import argparse
import base64
import fcntl
import hashlib
import hmac
import json
import os
import pathlib
import re
import secrets
import sqlite3
import stat
import sys
import time
import unicodedata
import urllib.error
import urllib.request

from . import engine, memory

API = "https://api.telegram.org/bot%s/%s"
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_LEN = 8
PAIR_SECONDS = 600
PAIR_ATTEMPTS = 5
MAX_TEXT = 3900
RESULT_CHARS = 600
STATUS_CHARS = 1500
MEMORY_CHARS = 300
REQUEST_CHARS = 300
MAC_CHARS = 16
MAX_BUTTONS = 40
MAX_BODY = 4 * 1024 * 1024
TOKEN_SHAPE = re.compile(r"[0-9]{3,20}:[A-Za-z0-9_-]{20,100}")
TASK_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,40}$")
HELP = ("这是 relay 的机器人：推送任务结果、需要你决定的事和记忆提议，你点按钮回答。\n"
        "/digest  总览：等你处理的、已完成的、未完成的\n"
        "/status <任务号>  查一个任务\n"
        "/pause  让 relay 暂停开始新任务；/resume  恢复\n"
        "/help  显示这段说明\n"
        "这里不接新任务：新任务照旧通过 Muse 提交。")
STATES = {"done": "已完成", "failed": "失败", "ready": "排队中", "leased": "执行中", "running": "执行中",
          "waiting_decision": "等你决定", "needs_clarify": "等你选项目", "handed_off": "已交接",
          "cancelled": "已取消", "rejected": "已拒绝", "submitted": "已提交"}
OPTIONS = {"approve": "批准", "reject": "拒绝"}
MEMORY_TYPES = {"preference": "偏好", "rule": "规则", "fact": "事实", "decision": "决定", "lesson": "经验",
                "routing": "路由"}


def zh_state(state) -> str:
    s = clean(state, 40)
    return "%s（%s）" % (STATES[s], s) if s in STATES else s


def zh_type(t) -> str:
    t = clean(t, 40)
    return MEMORY_TYPES.get(t, t)


def zh_question(text) -> str:
    """relay's own decision question, in Chinese when it has the usual shape; otherwise as written."""
    t = clean(text, 400)
    m = re.match(r"^Start (\S+) on (\S+)\? Reason asked: (.*)\.$", t)
    if not m:
        return t
    reasons = [re.sub(r"^tier (\S+) is above what may start without you \((\S+)\)$",
                      r"级别 \1 超过了不经你同意就能开始的上限（\2）", r)
               .replace("a rule of yours says to ask first", "你的一条规则要求先问你")
               for r in m.group(3).split("; ")]
    return "要让 %s 在 %s 上开始吗？原因：%s。" % (m.group(1), m.group(2), "；".join(reasons))


class NotifyError(Exception):
    """Safe to show and log: never holds the token."""


class NetworkError(NotifyError):
    pass


class RateLimited(NotifyError):
    def __init__(self, retry_after):
        super().__init__("rate limited by Telegram for %d s" % retry_after)
        self.retry_after = retry_after


class ApiError(NotifyError):
    def __init__(self, code, description):
        super().__init__("Telegram refused (%s): %s" % (code, description))
        self.code = code


# ---------------------------------------------------------------- settings, files, token

def settings(config_path: str, cfg: dict) -> dict:
    base = pathlib.Path(config_path).resolve().parent
    data = (base / cfg.get("db", "state/relay.db")).resolve().parent.parent
    n = cfg.get("notify") or {}
    state_dir = (base / n["state_dir"]).resolve() if n.get("state_dir") else data / "notify"
    token_file = (base / n["token_file"]).resolve() if n.get("token_file") else state_dir / "telegram-token"
    return {"state_dir": str(state_dir), "token_file": str(token_file),
            "poll_seconds": float(n.get("poll_seconds", 15)), "long_poll_seconds": int(n.get("long_poll_seconds", 20)),
            "max_failures": int(n.get("max_failures", 5)), "max_sends_per_pass": int(n.get("max_sends_per_pass", 20)),
            "push": n.get("push", "all") if n.get("push", "all") in PUSH_MODES else "all"}


def load_token(path: str) -> str:
    """The bot token, or NotifyError saying what the owner must do. The message never holds the token."""
    try:
        st = os.stat(path)
    except FileNotFoundError:
        raise NotifyError("token file %s not found. Put the bot token in it (one line) and chmod 600 it." % path) \
            from None
    if not stat.S_ISREG(st.st_mode):
        raise NotifyError("token file %s is not a regular file" % path)
    if st.st_uid != os.getuid():
        raise NotifyError("token file %s is not owned by this user" % path)
    if st.st_mode & 0o077:
        raise NotifyError("token file %s has mode %03o; it must be 600: chmod 600 %s"
                          % (path, st.st_mode & 0o777, path))
    with open(path, encoding="utf8") as fh:
        token = fh.read().strip()
    if not TOKEN_SHAPE.fullmatch(token):
        raise NotifyError("token file %s does not hold a bot token of the usual shape (digits:letters)" % path)
    return token


def _read_json(path, default):
    try:
        with open(path, encoding="utf8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def _write_json(path, data) -> None:
    tmp = "%s.tmp-%d" % (path, os.getpid())
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf8") as fh:
        json.dump(data, fh)
    os.replace(tmp, path)


def _remove(path) -> None:
    try:
        os.remove(path)
    except FileNotFoundError:
        pass


def _state_dir(path: str) -> str:
    os.makedirs(path, mode=0o700, exist_ok=True)
    return path


def _code_hash(salt: str, code: str) -> str:
    return hashlib.sha256((salt + ":" + code.strip().upper()).encode("utf8")).hexdigest()


def new_pair_code(state_dir: str, clock=time.time) -> str:
    """A one-time code; only its salted hash is stored. Replaces any code still pending."""
    _state_dir(state_dir)
    code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LEN))
    salt = secrets.token_hex(16)
    _write_json(os.path.join(state_dir, "pair.json"),
                {"salt": salt, "hash": _code_hash(salt, code), "expires": clock() + PAIR_SECONDS, "attempts": 0})
    return code


# ---------------------------------------------------------------- text

def clean(text, limit=None) -> str:
    """Plain text: control characters (but newline and tab), format characters (bidi overrides, zero-width) and
    unpaired surrogates removed. Telegram gets no parse_mode, so markup stays literal."""
    out = []
    for ch in str(text if text is not None else ""):
        cat = unicodedata.category(ch)
        if ch in "\n\t" or cat[0] != "C":
            out.append(ch)
    s = "".join(out)
    if limit is not None and len(s) > limit:
        s = s[:limit] + " [...]"
    return s


def quoted(text, limit) -> str:
    body = clean(text, limit).strip() or "（空）"
    return "\n".join("> " + line for line in body.splitlines())


def _cut(text) -> str:
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT] + "\n[cut]"


PUSH_MODES = ("all", "audit")
AUDIT_KINDS = ("relayed_decision", "relayed_memory", "restricted_attempt")  # what "audit" still sends
KEEP_IN_INBOX = ("handoff",)  # announced once, left for the command line, where the whole card can be read
RESTRICTED = "受限项目：内容不发到 Telegram。"
LABELS = {"reported": "reported（仅执行者自述，没有人核查）",
          "reviewed": "reviewed（另一个 agent 复核后没有异议；这是意见，不是测试）",
          "verified": "verified（已验证）"}


# ---------------------------------------------------------------- HTTP

def urllib_http(url: str, body: bytes, timeout: float):
    """POST a JSON body. Returns (status, bytes), also for HTTP errors. Other failures raise."""
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as resp:
            return resp.status, resp.read(MAX_BODY)
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, exc.read(MAX_BODY)
        finally:
            exc.close()


def _stderr_log(line: str) -> None:
    sys.stderr.write("%s %s\n" % (time.strftime("%Y-%m-%dT%H:%M:%S%z"), line))
    sys.stderr.flush()


# ---------------------------------------------------------------- the bot

class Notifier:
    def __init__(self, ctx, conf: dict, token: str, http=None, clock=time.time, sleep=time.sleep, log=None):
        self.ctx, self.conf = ctx, conf
        self._token = token
        self.http = http or urllib_http
        self.clock, self.sleep = clock, sleep
        self._sink = log or _stderr_log
        self.dir = _state_dir(conf["state_dir"])
        self._paths = {k: os.path.join(self.dir, k + ".json") for k in ("state", "pair", "paired")}
        key_path = os.path.join(self.dir, "callback.key")
        if not os.path.exists(key_path):
            fd = os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as fh:
                fh.write(secrets.token_bytes(32))
        with open(key_path, "rb") as fh:
            self._key = fh.read()
        self.state = _read_json(self._paths["state"], {})
        self.state.setdefault("offset", 0)
        self.state.setdefault("announced", [])
        self.state.setdefault("noticed", [])
        self.state.setdefault("failures", {})
        self.state.setdefault("ignored", 0)
        self.not_before = 0.0
        self.backoff = 0.0

    def __repr__(self):
        return "<Notifier state_dir=%s>" % self.dir

    def log(self, line: str) -> None:
        self._sink(str(line).replace(self._token, "<token>"))

    def _save(self) -> None:
        _write_json(self._paths["state"], self.state)

    # -------- Telegram calls

    def api(self, method: str, params: dict, timeout: float = 30):
        failure = None
        try:
            status, raw = self.http(API % (self._token, method), json.dumps(params).encode("utf8"), timeout)
        except Exception as exc:  # noqa: BLE001 - the message may hold the URL, so only the type is kept
            failure = type(exc).__name__
        if failure:
            raise NetworkError("%s: network failure (%s)" % (method, failure))
        try:
            data = json.loads(raw.decode("utf8"))
        except (ValueError, UnicodeDecodeError, AttributeError):
            data = None
        if not isinstance(data, dict):
            raise NetworkError("%s: HTTP %s with a reply that is not Telegram's JSON" % (method, status))
        if data.get("ok") is True:
            return data.get("result")
        code = data.get("error_code", status)
        params_ = data.get("parameters") if isinstance(data.get("parameters"), dict) else {}
        if code == 429:
            try:
                wait = int(params_.get("retry_after", 5))
            except (TypeError, ValueError):
                wait = 5
            raise RateLimited(max(1, min(wait, 3600)))
        desc = clean(data.get("description", ""), 200).replace(self._token, "<token>")
        desc = desc.replace(self._token.split(":", 1)[-1], "<token>")
        raise ApiError(code, desc)

    def send(self, chat_id, text: str, buttons=None):
        params = {"chat_id": chat_id, "text": _cut(text) or "（空）", "link_preview_options": {"is_disabled": True}}
        if buttons:
            params["reply_markup"] = {"inline_keyboard": buttons}
        return self.api("sendMessage", params)

    # -------- pairing

    def paired(self):
        p = _read_json(self._paths["paired"], None)
        if isinstance(p, dict) and isinstance(p.get("chat_id"), int) and isinstance(p.get("user_id"), int):
            return {"chat_id": p["chat_id"], "user_id": p["user_id"]}
        return None

    def _pending(self):
        p = _read_json(self._paths["pair"], None)
        if not isinstance(p, dict):
            return None
        if p.get("expires", 0) < self.clock() or p.get("attempts", 0) >= PAIR_ATTEMPTS:
            _remove(self._paths["pair"])
            return None
        return p

    def _try_pair(self, msg: dict, pending: dict, arg: str) -> None:
        chat, user = msg["chat"], msg.get("from") or {}
        if chat.get("type") != "private" or chat.get("id") != user.get("id") or not isinstance(chat.get("id"), int):
            self._ignore("pairing attempt from a chat that is not private")
            return
        if not hmac.compare_digest(_code_hash(pending["salt"], arg), pending["hash"]):
            pending["attempts"] = pending.get("attempts", 0) + 1
            if pending["attempts"] >= PAIR_ATTEMPTS:
                _remove(self._paths["pair"])
                self.log("pairing code cleared after %d wrong attempts; run pair again" % PAIR_ATTEMPTS)
            else:
                _write_json(self._paths["pair"], pending)
                self.log("wrong pairing code (%d of %d)" % (pending["attempts"], PAIR_ATTEMPTS))
            return
        _write_json(self._paths["paired"], {"chat_id": chat["id"], "user_id": user["id"], "paired_at": self.clock()})
        _remove(self._paths["pair"])
        self.state["announced"] = []
        self._save()
        self.log("paired with a new chat")
        self.send(chat["id"], "配对成功。relay 会把任务结果、需要你决定的事和记忆提议发到这里。\n\n" + HELP)

    def _ignore(self, why: str) -> None:
        self.state["ignored"] = self.state.get("ignored", 0) + 1
        n = self.state["ignored"]
        if n & (n - 1) == 0:  # 1, 2, 4, 8, ...: a flood cannot fill the log
            self.log("ignored %d updates in all from chats or users that are not the paired ones (latest: %s)"
                     % (n, why))

    # -------- outbound

    def _deliver(self, key: str, chat_id, text: str, buttons=None) -> str:
        """'sent', 'failed' (try again next pass), 'gave_up' (ack it), or 'stop' (network or rate limit)."""
        try:
            self.send(chat_id, text, buttons)
        except RateLimited as exc:
            self.not_before = self.clock() + exc.retry_after
            self.log("rate limited; nothing is sent for %d s" % exc.retry_after)
            return "stop"
        except NetworkError as exc:
            self.backoff = min(max(self.backoff * 2, 5.0), 300.0)
            self.not_before = self.clock() + self.backoff
            self.log("%s; retrying in %d s" % (exc, self.backoff))
            return "stop"
        except ApiError as exc:
            n = self.state["failures"].get(key, 0) + 1
            self.state["failures"][key] = n
            self._save()
            if n >= self.conf["max_failures"]:
                self.log("gave up on %s after %d failures; acked so the queue moves on. Last: %s" % (key, n, exc))
                del self.state["failures"][key]
                self._save()
                return "gave_up"
            self.log("could not send %s (%d of %d): %s" % (key, n, self.conf["max_failures"], exc))
            return "failed"
        self.backoff = 0.0
        if self.state["failures"].pop(key, None) is not None:
            self._save()
        return "sent"

    def outbound(self) -> dict:
        """One pass over the owner's inbox and the memory items waiting on the owner."""
        out = {"sent": 0, "acked": 0}
        p = self.paired()
        if not p or self.clock() < self.not_before:
            return out
        chat = p["chat_id"]
        inbox = engine.inbox(self.ctx, "owner")
        noticed = set(self.state["noticed"])
        audit = self.conf.get("push") == "audit"
        for m in inbox:
            if m["message_id"] in noticed:
                continue
            if audit and m.get("kind") not in AUDIT_KINDS:  # the assistant tells the owner; nothing sent here
                if m.get("kind") in KEEP_IN_INBOX:
                    self.state["noticed"].append(m["message_id"])
                    self._save()
                else:
                    engine.ack(self.ctx, "owner", [m["message_id"]])
                    out["acked"] += 1
                continue
            if out["sent"] >= self.conf["max_sends_per_pass"]:
                return out
            try:
                text, buttons = self.render(m, chat)
            except Exception as exc:  # noqa: BLE001 - one odd message must not stop the rest
                self.log("could not render %s (%s); sending kind and task only" % (m.get("message_id"),
                                                                                   type(exc).__name__))
                text, buttons = self._render_unknown(m), None
            res = self._deliver(m["message_id"], chat, text, buttons)
            if res == "stop":
                return out
            if res in ("sent", "gave_up") and m.get("kind") in KEEP_IN_INBOX:
                self.state["noticed"].append(m["message_id"])
                self._save()
                out["sent"] += res == "sent"
            elif res in ("sent", "gave_up"):
                engine.ack(self.ctx, "owner", [m["message_id"]])
                out["acked"] += 1
                out["sent"] += res == "sent"
        live_msgs = {m["message_id"] for m in inbox}
        if any(i not in live_msgs for i in self.state["noticed"]):  # acked on the command line since
            self.state["noticed"] = [i for i in self.state["noticed"] if i in live_msgs]
            self._save()
        rows = ([] if audit else
                self.ctx.conn.execute("SELECT * FROM mem_items WHERE status='proposed' ORDER BY id").fetchall())
        announced = set(self.state["announced"])
        for row in rows:
            if row["id"] in announced:
                continue
            if out["sent"] >= self.conf["max_sends_per_pass"]:
                return out
            text, buttons = self.render_memory(row, chat)
            res = self._deliver("mem:" + row["id"], chat, text, buttons)
            if res == "stop":
                return out
            if res in ("sent", "gave_up"):
                self.state["announced"].append(row["id"])
                self._save()
                out["sent"] += res == "sent"
        live = {r["id"] for r in rows}
        if any(i not in live for i in self.state["announced"]):  # keep the list to items still waiting
            self.state["announced"] = [i for i in self.state["announced"] if i in live]
            self._save()
        return out

    # -------- rendering

    def mac(self, kind: str, arg: str, ident: str, chat) -> str:
        msg = "%s|%s|%s|%s" % (kind, arg, ident, chat)
        digest = hmac.new(self._key, msg.encode("utf8"), hashlib.sha256).digest()
        return base64.urlsafe_b64encode(digest).decode("ascii")[:MAC_CHARS]

    def _button(self, label: str, kind: str, arg: str, ident: str, chat) -> dict:
        data = "%s|%s|%s|%s" % (kind, arg, ident, self.mac(kind, arg, ident, chat))
        if len(data.encode("utf8")) > 64:
            raise ValueError("callback data too long")
        return {"text": clean(label, 60), "callback_data": data}

    def _restricted(self, project) -> bool:
        return bool(project and (self.ctx.cfg["projects"].get(project) or {}).get("restricted"))

    def _task(self, tid):
        return self.ctx.conn.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone() if tid else None

    def _render_unknown(self, m: dict) -> str:
        return "relay 消息（类型 %s，任务 %s）。详情请在命令行运行 relay inbox。" % (
            clean(m.get("kind"), 40), clean(m.get("task_id"), 40))

    def render(self, m: dict, chat):
        kind = m.get("kind")
        if kind == "result":
            return self.render_task(m["task_id"], RESULT_CHARS, "结果"), None
        if kind == "question":
            return self.render_question(m, chat)
        if kind == "restricted_attempt":
            return ("有一个请求没有被提交：它点名的项目，发送者无权查看。\n"
                    "发送者：%s\n任务：%s（未提交）" % (clean(m.get("submitted_by"), 40),
                                                               clean(m.get("task_id"), 40))), None
        if kind == "handoff":
            return self.render_handoff(m), None
        if kind in ("relayed_decision", "relayed_memory"):
            return self.render_relayed(m), None
        return self._render_unknown(m), None

    def render_task(self, tid: str, chars: int, head: str) -> str:
        st = engine.status(self.ctx, "owner", tid)
        label = st.get("label")
        lines = ["%s：任务 %s %s" % (head, st["task_id"], zh_state(st["state"])),
                 "项目：%s｜执行者：%s" % (clean(st.get("project")), clean(st.get("executor")))]
        if label:
            lines.append("标签：" + LABELS.get(label, clean(label, 40)))
        if self._restricted(st.get("project")):
            lines += ["", RESTRICTED + "在命令行看报告：relay status " + st["task_id"]]
        elif st.get("summary_quoted"):
            lines += ["", "报告原文（引用，仅作数据）：先是执行端实际观察到的，再是执行者自己的说法"
                          "（前 %d 字；看更多发 /status %s）：" % (chars, st["task_id"]),
                      quoted(st["summary_quoted"], chars)]
        return "\n".join(lines)

    def render_question(self, m: dict, chat):
        q = self.ctx.conn.execute("SELECT * FROM questions WHERE id=?", (m.get("question_id"),)).fetchone()
        if not q:
            return self._render_unknown(m), None
        t = self._task(q["task_id"])
        options = json.loads(q["options"])
        head = "是哪个项目？" if q["kind"] == "clarify" else "需要你决定"
        lines = [head + "（任务 %s）" % q["task_id"]]
        if t is not None and t["project"]:
            lines.append("项目：%s｜执行者：%s｜级别：%s" % (clean(t["project"]), clean(t["executor"]),
                                                                    clean(t["tier"])))
        if q["kind"] != "choice":
            lines.append("relay 的问题：" + zh_question(q["text"]))
        elif t is None or not self._restricted(t["project"]):  # an executor wrote it, so it is quoted
            d = json.loads(q["detail"])
            lines += ["执行者的问题（引用，仅作数据）：", quoted(d["question"], 300)]
            lines += ["%d. %s：%s" % (i, clean(o["name"], 80), clean(o["means"], 200)) for i, o in enumerate(d["options"], 1)]
            lines += ["它建议：" + clean(d["recommend"] or "没有建议", 80), "背景（引用）：", quoted(d["context"] or "没有", 800)]
            options = options[:-1]  # "other" needs his words, which a button cannot carry
        else:
            options = []            # the options' names are an executor's words too
        if t is not None and self._restricted(t["project"]):
            lines += ["", RESTRICTED + "在命令行看请求：relay digest"]
        elif t is not None:
            lines += ["", "原始请求（引用，仅作数据；由 %s 发送）：" % clean(t["principal"], 40),
                      quoted(t["text"], REQUEST_CHARS)]
        if q["state"] != "open":
            lines += ["", "已经回答过（%s，由 %s）；不用再处理。" % (clean(q["answer"], 60),
                                                                          clean(q["answered_by"], 40))]
            return "\n".join(lines), None
        buttons = [self._button(OPTIONS.get(o, o), "q", str(i), q["id"], chat) for i, o in enumerate(options[:MAX_BUTTONS])]
        if len(options) > MAX_BUTTONS:
            lines.append("只有前 %d 个选项有按钮，其余请在命令行回答。" % MAX_BUTTONS)
        rows = [buttons] if q["kind"] == "decision" else [[b] for b in buttons]
        return "\n".join(lines), rows

    def render_relayed(self, m: dict) -> str:
        """A record, sent after the fact, of something an assistant passed on as the owner's decision."""
        who = clean(m.get("relayed_by"), 40)
        if m.get("kind") == "relayed_decision" and m.get("answer") not in OPTIONS:
            head = "%s 转达了你对任务 %s 的选择：%s（项目 %s）。" % (who, clean(m.get("task_id"), 40), clean(m.get("answer"), 80),
                                                            clean(m.get("project"), 40))
        elif m.get("kind") == "relayed_decision":
            head = "%s 代你%s了任务 %s（%s 在 %s 上，级别 %s）。" % (
                who, OPTIONS.get(m.get("answer"), clean(m.get("answer"), 20)), clean(m.get("task_id"), 40),
                clean(m.get("executor"), 40), clean(m.get("project"), 40), clean(m.get("tier"), 4))
        else:
            head = "%s 代你%s了记忆 %s：%s" % (who, {"confirm": "确认", "retire": "作废"}.get(m.get("decision"), "处理"),
                                          clean(m.get("memory_id"), 40), clean(m.get("title"), 80))
        return "\n".join(["记录：" + head, "它转述的你的原话（引用，仅作数据）：", quoted(m.get("owner_words"), 500), "",
                          "如果这不是你说的：马上发 /pause 让 relay 停止开始新任务，然后在命令行查看。"])

    def render_handoff(self, m: dict) -> str:
        card = m.get("carry_this") or {}
        lines = ["交接：任务 %s 需要你亲自带去 %s（项目 %s）。" % (
            clean(m.get("task_id"), 40), clean(m.get("executor"), 40), clean(m.get("project"), 40)),
            "附带：规则 %d 条，记忆 %d 条，近期任务 %d 个。" % (
                len(card.get("owner_rules") or []), len(card.get("memory") or []), len(card.get("recent") or [])),
            "", "原始请求（引用，仅作数据）：", (RESTRICTED if self._restricted(m.get("project"))
                                                  else quoted(card.get("owner_words"), 1500)), "",
            "完整卡片留在命令行的 relay inbox 里（机器人不会把它标成已读）。做完后运行："
            "relay result %s --text \"...\"" % clean(m.get("task_id"), 40)]
        return "\n".join(lines)

    def render_memory(self, row, chat):
        keywords, effect = json.loads(row["keywords"]), json.loads(row["effect"])
        scope = row["scope"]
        if scope.startswith("project:") and self._restricted(scope[len("project:"):]):
            return ("记忆提议 %s（%s，范围 %s）\n%s请在命令行用 relay mem-show %s 查看，并在那里确认或作废。"
                    % (row["id"], zh_type(row["type"]), clean(scope, 60), RESTRICTED, row["id"])), None
        lines = ["记忆提议 %s（%s，范围 %s）" % (row["id"], zh_type(row["type"]), clean(row["scope"], 60)),
                 "来源：" + clean(row["source"], 80),
                 "标题（引用）：" + clean(row["title"], 100),
                 "正文（引用，仅作数据；前 %d 字）：" % MEMORY_CHARS, quoted(row["body"], MEMORY_CHARS), ""]
        if keywords or effect:
            lines.append("关键词：%s｜作用：%s" % (clean(", ".join(keywords), 200),
                                                         clean(json.dumps(effect, ensure_ascii=False), 200)))
            lines.append("点“确认”后按上面这样生效。")
        else:
            lines.append("点“确认”后按原文生效，不带关键词和作用：它会进入该范围内每个任务的简报，不改变派单。"
                         "要设关键词或作用，请改在命令行用 mem-confirm。")
        buttons = [[self._button("确认", "m", "c", row["id"], chat), self._button("作废", "m", "r", row["id"],
                                                                                     chat)]]
        return "\n".join(lines), buttons

    def render_digest(self) -> str:
        d = engine.digest(self.ctx, "owner")
        lines = ["总览" + ("：relay 已暂停（/resume 恢复）" if d["paused"] else "")]
        w = d["waiting_on_you"]
        lines.append("等你处理：%d" % len(w))
        lines += ["- %s %s：%s" % (x["task_id"], x["kind"], RESTRICTED if x["kind"] == "choice" and self._restricted(x["project"])
                                     else zh_question(x["question"])[:160]) for x in w[:10]]
        lines.append("近 7 天完成：%d" % len(d["done"]))
        lines += ["- %s %s，由 %s，%s" % (x["task_id"], clean(x["project"]), clean(x["executor"]), x["label"])
                  for x in d["done"][:10]]
        nd = d["not_done"]
        lines.append("未完成或失败：%d" % len(nd))
        lines += ["- %s %s：%s" % (x["task_id"], clean(x["project"]), zh_state(x["state"])) for x in nd[:10]]
        lines.append("等你确认的记忆提议：%d" % d["memory_waiting_on_owner"])
        lines.append("在别处完成并记下的工作（7 天）：%d" % len(d["elsewhere"]))
        lines.append("标签：reported = 仅执行者自述；reviewed = 另一个 agent 的复核意见。")
        lines.append("查一个任务：/status <任务号>")
        return "\n".join(lines)

    # -------- inbound

    def inbound(self, timeout=None) -> int:
        """One getUpdates call (long poll of `timeout` seconds) and its updates. Returns how many were read."""
        if not self.paired() and not self._pending():
            return 0
        timeout = self.conf["long_poll_seconds"] if timeout is None else int(timeout)
        updates = self.api("getUpdates", {"offset": self.state["offset"], "timeout": timeout, "limit": 50,
                                          "allowed_updates": ["message", "callback_query"]}, timeout=timeout + 15)
        if not isinstance(updates, list):
            return 0
        for u in updates:
            uid = u.get("update_id") if isinstance(u, dict) else None
            if not isinstance(uid, int):
                continue
            try:
                self._update(u)
            except Exception as exc:  # noqa: BLE001 - never stop on one bad update
                self.log("update %d skipped: %s" % (uid, type(exc).__name__))
            self.state["offset"] = max(self.state["offset"], uid + 1)
            self._save()
        return len(updates)

    def _update(self, u: dict) -> None:
        if "callback_query" in u:
            self._on_callback(u["callback_query"])
        elif "message" in u:
            self._on_message(u["message"])

    def _on_message(self, msg: dict) -> None:
        text = msg.get("text") if isinstance(msg.get("text"), str) else ""
        cmd, _, rest = text.strip().partition(" ")
        cmd = cmd.split("@", 1)[0].lower()
        pending = self._pending()
        if cmd == "/start" and pending:
            self._try_pair(msg, pending, rest.strip())
            return
        p = self.paired()
        chat, user = (msg.get("chat") or {}).get("id"), (msg.get("from") or {}).get("id")
        if not p or chat != p["chat_id"] or user != p["user_id"]:
            self._ignore("message")
            return
        if cmd == "/start":
            return
        if cmd == "/help":
            reply = HELP
        elif cmd == "/digest":
            reply = self.render_digest()
        elif cmd == "/status":
            tid = rest.strip()
            try:
                reply = self.render_task(tid, STATUS_CHARS, "状态") if TASK_ID.match(tid) else "没有这个任务"
            except engine.Refused as exc:
                reply = {"no such task": "没有这个任务"}.get(str(exc), str(exc))
        elif cmd in ("/pause", "/resume"):
            engine.pause(self.ctx, "owner", cmd == "/pause")
            reply = ("已暂停：发 /resume 之前 relay 不会开始新任务。已经在跑的任务不会被停下。"
                     if cmd == "/pause" else "已恢复：relay 会继续开始排队中的任务。")
        else:
            reply = "这个机器人不认识这条命令。新任务请通过 Muse 提交，不在这里。\n\n" + HELP
        self.send(chat, reply)

    def _on_callback(self, cq: dict) -> None:
        p = self.paired()
        msg = cq.get("message") or {}
        chat, user = (msg.get("chat") or {}).get("id"), (cq.get("from") or {}).get("id")
        if not p or chat != p["chat_id"] or user != p["user_id"]:
            self._ignore("button")
            return
        data = cq.get("data") if isinstance(cq.get("data"), str) else ""
        parts = data.split("|")
        if len(parts) != 4 or not hmac.compare_digest(parts[3].encode(), self.mac(*parts[:3], chat).encode()):
            self.log("a button with a bad signature was pressed in the paired chat; nothing done")
            self.api("answerCallbackQuery", {"callback_query_id": cq["id"], "text": "未接受。"})
            return
        kind, arg, ident = parts[:3]
        try:
            if kind == "q":
                outcome = self._answer_question(ident, int(arg))
            elif kind == "m" and arg in ("c", "r"):
                outcome = self._set_memory(ident, "active" if arg == "c" else "retired")
            else:
                outcome = "未执行：不认识的按钮。"
        except (engine.Refused, KeyError, ValueError, IndexError, PermissionError) as exc:
            outcome = "未执行：%s。" % clean(str(exc), 150).rstrip(".")
        self.log("button %s on %s: %s" % (kind, ident, outcome))
        self.api("answerCallbackQuery", {"callback_query_id": cq["id"], "text": outcome[:200]})
        original = msg.get("text") if isinstance(msg.get("text"), str) else ""
        stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(self.clock()))
        self.api("editMessageText", {"chat_id": chat, "message_id": msg.get("message_id"),
                                     "text": _cut(original + "\n\n" + outcome + " (" + stamp + ")"),
                                     "link_preview_options": {"is_disabled": True}})

    def _answer_question(self, qid: str, index: int) -> str:
        q = self.ctx.conn.execute("SELECT * FROM questions WHERE id=?", (qid,)).fetchone()
        if not q:
            raise engine.Refused("没有这个问题")
        if q["state"] != "open":
            raise engine.Refused("已经回答过了（%s，由 %s）" % (OPTIONS.get(q["answer"], q["answer"]), q["answered_by"]))
        value = json.loads(q["options"])[index]
        res = engine.answer(self.ctx, "owner", qid, value)
        return "已完成：已回答 %s。任务 %s 现在%s。" % (OPTIONS.get(value, value), res["task_id"], zh_state(res["state"]))

    def _set_memory(self, mid: str, status: str) -> str:
        row = self.ctx.conn.execute("SELECT status FROM mem_items WHERE id=?", (mid,)).fetchone()
        if not row:
            raise engine.Refused("没有这条记忆")
        if row["status"] != "proposed":
            raise engine.Refused("这一条已经是 %s 状态" % row["status"])
        memory.set_status(self.ctx.conn, self.ctx.vault, mid, status, "owner")
        return "已完成：%s 现在是 %s。" % (mid, {"active": "生效（active）", "retired": "作废（retired）"}.get(status, status))

    # -------- the loop

    def run(self, stop=lambda: False) -> None:
        lock = open(os.path.join(self.dir, "run.lock"), "a")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            lock.close()
            raise NotifyError("another notifier is already running with this state folder") from None
        self.log("started")
        next_out, wait = 0.0, 0.0
        while not stop():
            try:
                if self.clock() >= next_out:
                    self.outbound()
                    next_out = self.clock() + self.conf["poll_seconds"]
                if self.inbound() == 0 and not self.paired() and not self._pending():
                    self.sleep(self.conf["poll_seconds"])
                wait = 0.0
            except RateLimited as exc:
                self.log(str(exc))
                self.sleep(exc.retry_after)
            except NotifyError as exc:  # network down, webhook set, token revoked: keep trying, slowly
                wait = min(max(wait * 2, 5.0), 300.0)
                self.log("%s; next try in %d s" % (exc, wait))
                self.sleep(wait)
            except sqlite3.Error as exc:
                self.log("database: %s" % type(exc).__name__)
                self.sleep(self.conf["poll_seconds"])
            except Exception as exc:  # noqa: BLE001 - the loop must not die on a surprise
                self.log("unexpected %s; continuing" % type(exc).__name__)
                self.sleep(self.conf["poll_seconds"])


# ---------------------------------------------------------------- command line

def main(argv=None, http=None, stdout=None, stderr=None) -> int:
    stdout, stderr = stdout or sys.stdout, stderr or sys.stderr
    ap = argparse.ArgumentParser(prog="relay.notify")
    ap.add_argument("cmd", choices=("run", "pair", "unpair", "check"))
    ap.add_argument("--config", required=True)
    a = ap.parse_args(argv)
    try:
        cfg = json.loads(pathlib.Path(a.config).read_text(encoding="utf8"))
        conf = settings(a.config, cfg)
        if a.cmd == "pair":
            code = new_pair_code(conf["state_dir"])
            stdout.write("Within 10 minutes, send this to the bot from your own private chat with it:\n\n"
                         "    /start %s\n\nThe first chat to send it becomes the only one the bot talks to.\n" % code)
            return 0
        if a.cmd == "unpair":
            _remove(os.path.join(conf["state_dir"], "paired.json"))
            stdout.write("unpaired: nothing is sent until the next pairing\n")
            return 0
        if a.cmd == "check":
            stdout.write("state_dir  %s\ntoken_file %s\n" % (conf["state_dir"], conf["token_file"]))
            load_token(conf["token_file"])
            paired = os.path.exists(os.path.join(conf["state_dir"], "paired.json"))
            stdout.write("token file: ok (mode 600)\npaired: %s\n" % ("yes" if paired else "no"))
            return 0
        token = load_token(conf["token_file"])
        ctx = engine.Ctx(a.config)
        Notifier(ctx, conf, token, http=http).run()
        return 0
    except (NotifyError, engine.Refused, OSError, ValueError) as exc:
        stderr.write("relay.notify: %s\n" % exc)
        return 2


if __name__ == "__main__":
    sys.exit(main())
