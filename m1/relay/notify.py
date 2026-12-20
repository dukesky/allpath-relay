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
HELP = ("relay's bot. It sends results, decisions and memory proposals, and takes your answers from its buttons.\n"
        "/digest  what is waiting, done and open\n"
        "/status <task id>  one task\n"
        "/pause  stop relay starting new work;  /resume  start again\n"
        "/help  this text\n"
        "It does not take new tasks: file them through the assistant as before.")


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
            "max_failures": int(n.get("max_failures", 5)), "max_sends_per_pass": int(n.get("max_sends_per_pass", 20))}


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
    body = clean(text, limit).strip() or "(empty)"
    return "\n".join("> " + line for line in body.splitlines())


def _cut(text) -> str:
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT] + "\n[cut]"


KEEP_IN_INBOX = ("handoff",)  # announced once, left for the command line, where the whole card can be read
RESTRICTED = "Restricted project: its text is not sent to Telegram."
LABELS = {"reported": "reported: the executor's own claim; nothing has checked it",
          "reviewed": "reviewed: a second agent read the change and raised no concerns (an opinion, not a test)",
          "verified": "verified"}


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
        params = {"chat_id": chat_id, "text": _cut(text) or "(empty)", "link_preview_options": {"is_disabled": True}}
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
        self.send(chat["id"], "Paired. relay will send results, decisions and memory proposals here.\n\n" + HELP)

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
        for m in inbox:
            if m["message_id"] in noticed:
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
        rows = self.ctx.conn.execute("SELECT * FROM mem_items WHERE status='proposed' ORDER BY id").fetchall()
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
        return "relay message of kind %s for task %s. Details: relay inbox on the command line." % (
            clean(m.get("kind"), 40), clean(m.get("task_id"), 40))

    def render(self, m: dict, chat):
        kind = m.get("kind")
        if kind == "result":
            return self.render_task(m["task_id"], RESULT_CHARS, "Result"), None
        if kind == "question":
            return self.render_question(m, chat)
        if kind == "restricted_attempt":
            return ("A request was NOT filed: it names a project its sender may not see.\n"
                    "Sent by: %s\nTask: %s (state unfiled)" % (clean(m.get("submitted_by"), 40),
                                                               clean(m.get("task_id"), 40))), None
        if kind == "handoff":
            return self.render_handoff(m), None
        return self._render_unknown(m), None

    def render_task(self, tid: str, chars: int, head: str) -> str:
        st = engine.status(self.ctx, "owner", tid)
        label = st.get("label")
        lines = ["%s: task %s is %s" % (head, st["task_id"], st["state"]),
                 "Project: %s | executor: %s" % (clean(st.get("project")), clean(st.get("executor")))]
        if label:
            lines.append("Label: " + LABELS.get(label, clean(label, 40)))
        if self._restricted(st.get("project")):
            lines += ["", RESTRICTED + " Read the report with: relay status " + st["task_id"]]
        elif st.get("summary_quoted"):
            lines += ["", "Report, quoted as data: the worker's observations first, then the executor's account "
                          "(first %d characters; /status %s for more):" % (chars, st["task_id"]),
                      quoted(st["summary_quoted"], chars)]
        return "\n".join(lines)

    def render_question(self, m: dict, chat):
        q = self.ctx.conn.execute("SELECT * FROM questions WHERE id=?", (m.get("question_id"),)).fetchone()
        if not q:
            return self._render_unknown(m), None
        t = self._task(q["task_id"])
        options = json.loads(q["options"])
        head = "Decision needed" if q["kind"] == "decision" else "Which project?"
        lines = [head + " (task %s)" % q["task_id"]]
        if t is not None and t["project"]:
            lines.append("Project: %s | executor: %s | tier: %s" % (clean(t["project"]), clean(t["executor"]),
                                                                    clean(t["tier"])))
        lines.append("relay asks: " + clean(q["text"], 400))
        if t is not None and self._restricted(t["project"]):
            lines += ["", RESTRICTED + " Read the request with: relay digest"]
        elif t is not None:
            lines += ["", "The request, quoted as data (sent by %s):" % clean(t["principal"], 40),
                      quoted(t["text"], REQUEST_CHARS)]
        if q["state"] != "open":
            lines += ["", "Already answered (%s by %s); nothing to do." % (clean(q["answer"], 60),
                                                                          clean(q["answered_by"], 40))]
            return "\n".join(lines), None
        buttons = [self._button(o, "q", str(i), q["id"], chat) for i, o in enumerate(options[:MAX_BUTTONS])]
        if len(options) > MAX_BUTTONS:
            lines.append("Only the first %d options have buttons; use the command line for others." % MAX_BUTTONS)
        rows = [buttons] if q["kind"] == "decision" else [[b] for b in buttons]
        return "\n".join(lines), rows

    def render_handoff(self, m: dict) -> str:
        card = m.get("carry_this") or {}
        lines = ["Hand-off: task %s is for you to carry to %s (project %s)." % (
            clean(m.get("task_id"), 40), clean(m.get("executor"), 40), clean(m.get("project"), 40)),
            "Rules attached: %d, memory items: %d, earlier tasks: %d." % (
                len(card.get("owner_rules") or []), len(card.get("memory") or []), len(card.get("recent") or [])),
            "", "The request, quoted as data:", (RESTRICTED if self._restricted(m.get("project"))
                                                  else quoted(card.get("owner_words"), 1500)), "",
            "The full card stays in relay inbox on the command line (this bot leaves it unacked). When done: "
            "relay result %s --text \"...\"" % clean(m.get("task_id"), 40)]
        return "\n".join(lines)

    def render_memory(self, row, chat):
        keywords, effect = json.loads(row["keywords"]), json.loads(row["effect"])
        scope = row["scope"]
        if scope.startswith("project:") and self._restricted(scope[len("project:"):]):
            return ("Memory proposal %s (%s, scope %s)\n%s Read it with: relay mem-show %s; confirm or retire it "
                    "there." % (row["id"], row["type"], clean(scope, 60), RESTRICTED, row["id"])), None
        lines = ["Memory proposal %s (%s, scope %s)" % (row["id"], row["type"], clean(row["scope"], 60)),
                 "Source: " + clean(row["source"], 80),
                 "Title, quoted: " + clean(row["title"], 100),
                 "Text, quoted as data (first %d characters):" % MEMORY_CHARS, quoted(row["body"], MEMORY_CHARS), ""]
        if keywords or effect:
            lines.append("Keywords: %s | effect: %s" % (clean(", ".join(keywords), 200),
                                                         clean(json.dumps(effect, ensure_ascii=False), 200)))
            lines.append("Confirm makes it active exactly like this.")
        else:
            lines.append("Confirm makes it active as written, with no keywords and no effect: it goes into every "
                         "brief in its scope and changes no routing. To set keywords or an effect, use mem-confirm "
                         "on the command line instead.")
        buttons = [[self._button("Confirm", "m", "c", row["id"], chat), self._button("Retire", "m", "r", row["id"],
                                                                                     chat)]]
        return "\n".join(lines), buttons

    def render_digest(self) -> str:
        d = engine.digest(self.ctx, "owner")
        lines = ["Digest" + (" - relay is PAUSED (/resume)" if d["paused"] else "")]
        w = d["waiting_on_you"]
        lines.append("Waiting on you: %d" % len(w))
        lines += ["- %s %s: %s" % (x["task_id"], x["kind"], clean(x["question"], 120)) for x in w[:10]]
        lines.append("Done in the last 7 days: %d" % len(d["done"]))
        lines += ["- %s %s via %s, %s" % (x["task_id"], clean(x["project"]), clean(x["executor"]), x["label"])
                  for x in d["done"][:10]]
        nd = d["not_done"]
        lines.append("Open or failed: %d" % len(nd))
        lines += ["- %s %s: %s" % (x["task_id"], clean(x["project"]), x["state"]) for x in nd[:10]]
        lines.append("Memory proposals waiting on you: %d" % d["memory_waiting_on_owner"])
        lines.append("Work noted elsewhere (7 days): %d" % len(d["elsewhere"]))
        lines.append("Labels: reported = the executor's own claim; reviewed = a second agent's opinion.")
        lines.append("/status <task id> for one task.")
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
                reply = self.render_task(tid, STATUS_CHARS, "Status") if TASK_ID.match(tid) else "no such task"
            except engine.Refused as exc:
                reply = str(exc)
        elif cmd in ("/pause", "/resume"):
            engine.pause(self.ctx, "owner", cmd == "/pause")
            reply = ("Paused: relay starts nothing new until /resume. Work already running is not stopped."
                     if cmd == "/pause" else "Resumed: relay starts ready work again.")
        else:
            reply = "Not a command this bot knows. New tasks are filed through the assistant, not here.\n\n" + HELP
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
            self.api("answerCallbackQuery", {"callback_query_id": cq["id"], "text": "Not accepted."})
            return
        kind, arg, ident = parts[:3]
        try:
            if kind == "q":
                outcome = self._answer_question(ident, int(arg))
            elif kind == "m" and arg in ("c", "r"):
                outcome = self._set_memory(ident, "active" if arg == "c" else "retired")
            else:
                outcome = "Nothing done: unknown button."
        except (engine.Refused, KeyError, ValueError, IndexError, PermissionError) as exc:
            outcome = "Nothing done: %s." % clean(str(exc), 150).rstrip(".")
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
            raise engine.Refused("no such question")
        if q["state"] != "open":
            raise engine.Refused("already answered (%s by %s)" % (q["answer"], q["answered_by"]))
        value = json.loads(q["options"])[index]
        res = engine.answer(self.ctx, "owner", qid, value)
        return "Done: answered %s. Task %s is now %s." % (value, res["task_id"], res["state"])

    def _set_memory(self, mid: str, status: str) -> str:
        row = self.ctx.conn.execute("SELECT status FROM mem_items WHERE id=?", (mid,)).fetchone()
        if not row:
            raise engine.Refused("no such memory item")
        if row["status"] != "proposed":
            raise engine.Refused("the item is already %s" % row["status"])
        memory.set_status(self.ctx.conn, self.ctx.vault, mid, status, "owner")
        return "Done: %s is now %s." % (mid, status)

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
