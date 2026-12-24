"""Forced-command entry point for a restricted SSH key.

In ~/.ssh/authorized_keys on the control host, one line per key:

    restrict,command="/usr/bin/python3 -m relay.gate --principal muse --config /path/config.json" ssh-ed25519 AAAA...

Whatever the caller asked to run arrives in SSH_ORIGINAL_COMMAND and is parsed here as *arguments*, never executed.
The principal comes from the key (this command line), never from the caller.
"""
from __future__ import annotations

import argparse
import json
import os
import shlex
import sys

from . import engine

ALLOWED = {
    "muse": ("submit", "digest", "projects", "status", "inbox", "ack", "answer", "remember", "mem-decide",
             "feedback", "progress"),
    "worker": ("worker-next", "worker-report", "note", "card"),
}
MAX_LINE = 6000


class _Quiet(argparse.ArgumentParser):
    def error(self, message):  # never print usage or the caller's text back
        raise ValueError(message)


def _parser(principal: str) -> argparse.ArgumentParser:
    ap = _Quiet(prog="relay", add_help=False)
    sub = ap.add_subparsers(dest="cmd")
    allowed = ALLOWED[principal]
    if "submit" in allowed:
        s = sub.add_parser("submit", add_help=False)
        s.add_argument("--text", required=True)
        s.add_argument("--project")
        s.add_argument("--external-id")
        s.add_argument("--kind")
        sub.add_parser("digest", add_help=False)
        sub.add_parser("projects", add_help=False)
        s = sub.add_parser("progress", add_help=False)
        s.add_argument("project")
        s = sub.add_parser("status", add_help=False)
        s.add_argument("task_id")
        sub.add_parser("inbox", add_help=False)
        s = sub.add_parser("ack", add_help=False)
        s.add_argument("ids", nargs="+")
        s.add_argument("--told-owner", action="store_true")
        s = sub.add_parser("answer", add_help=False)
        s.add_argument("question_id")
        s.add_argument("value")
        s.add_argument("--owner-words")
    if "mem-decide" in allowed:
        s = sub.add_parser("mem-decide", add_help=False)
        s.add_argument("memory_id")
        s.add_argument("decision")
        s.add_argument("--owner-words", required=True)
    if "feedback" in allowed:
        s = sub.add_parser("feedback", add_help=False)
        s.add_argument("task_id")
        s.add_argument("verdict")
        s.add_argument("--owner-words", required=True)
    if "remember" in allowed:
        s = sub.add_parser("remember", add_help=False)
        s.add_argument("--text", required=True)
        s.add_argument("--project")
        s.add_argument("--kind")
    if "worker-next" in allowed:
        s = sub.add_parser("worker-next", add_help=False)
        s.add_argument("--executors", required=True)
        s = sub.add_parser("worker-report", add_help=False)
        s.add_argument("--task", required=True)
        s.add_argument("--lease", required=True)
        s.add_argument("--status", required=True)
        s.add_argument("--session")
        s.add_argument("--reviewed-by")
        s.add_argument("--verdict")
    if "card" in allowed:
        s = sub.add_parser("card", add_help=False)
        s.add_argument("--project", required=True)
        s.add_argument("--source", required=True)
    if "note" in allowed:
        s = sub.add_parser("note", add_help=False)
        s.add_argument("--project", required=True)
        s.add_argument("--source", required=True)
        s.add_argument("--session")
    return ap


def handle(principal: str, config: str, original: str, stdin_text: str = "") -> dict:
    """Returns a JSON-serialisable reply. Never raises for a bad request; never echoes the request back."""
    if principal not in ALLOWED:
        return {"ok": False, "error": "unknown gate principal"}
    if not original or len(original) > MAX_LINE or any(ord(c) < 32 and c not in "\t" for c in original):
        return {"ok": False, "error": "empty, too long, or contains control characters"}
    try:
        argv = shlex.split(original)
    except ValueError:
        return {"ok": False, "error": "could not parse the request"}
    if argv and argv[0] == "relay":
        argv = argv[1:]
    ap = _parser(principal)
    try:
        args = ap.parse_args(argv)
    except (ValueError, SystemExit):
        return {"ok": False, "error": "not an allowed command; allowed: " + ", ".join(ALLOWED[principal])}
    if not args.cmd:
        return {"ok": False, "error": "no command; allowed: " + ", ".join(ALLOWED[principal])}
    try:
        ctx = engine.Ctx(config)
        auto = bool(ctx.cfg.get("tick_on_call"))  # a control host with no daemon: each call does a dispatcher pass
        if auto:
            engine.tick(ctx)
        if args.cmd == "submit":
            res = engine.submit(ctx, principal, args.text, args.project, args.external_id, args.kind)
        elif args.cmd == "digest":
            res = engine.digest(ctx, principal)
        elif args.cmd == "projects":
            res = engine.projects(ctx, principal)
        elif args.cmd == "progress":
            res = engine.progress(ctx, principal, args.project)
        elif args.cmd == "status":
            res = engine.status(ctx, principal, args.task_id)
        elif args.cmd == "inbox":
            res = engine.read_inbox(ctx, principal)
        elif args.cmd == "ack":
            res = {"acked": engine.read_ack(ctx, principal, args.ids, args.told_owner)}
        elif args.cmd == "answer":
            res = engine.answer(ctx, principal, args.question_id, args.value, args.owner_words)
        elif args.cmd == "mem-decide":
            res = engine.mem_decide(ctx, principal, args.memory_id, args.decision, args.owner_words)
        elif args.cmd == "feedback":
            res = engine.feedback(ctx, principal, args.task_id, args.verdict, args.owner_words)
        elif args.cmd == "remember":
            res = engine.remember(ctx, principal, args.text, args.project, args.kind)
        elif args.cmd == "worker-next":
            res = {"brief": engine.worker_next(ctx, principal, args.executors.split(","))}
        elif args.cmd == "worker-report":
            res = engine.worker_report(ctx, principal, args.task, args.lease, args.status,
                                       stdin_text[: engine.MAX_SUMMARY * 4], args.session,
                                       args.reviewed_by, args.verdict)
        elif args.cmd == "card":
            res = engine.put_card(ctx, principal, args.project, args.source, stdin_text[:engine.MAX_CARD * 4])
        elif args.cmd == "note":
            res = engine.note(ctx, principal, args.project, args.source, args.session,
                              stdin_text[: engine.MAX_NOTE * 4])
        else:  # pragma: no cover - argparse already rejects
            return {"ok": False, "error": "not allowed"}
        if auto and args.cmd in ("submit", "answer", "feedback", "worker-report"):
            engine.tick(ctx)  # so a hand-off card or a requeue shows up in the very next digest
    except engine.Refused as exc:
        return {"ok": False, "error": str(exc)}
    return dict(ok=True, **res) if isinstance(res, dict) else {"ok": True, "result": res}


STDIN_VERBS = ("worker-report", "note", "card")


def _wants_stdin(original: str) -> bool:
    """Only the verbs that carry text on standard input read it."""
    try:
        argv = shlex.split(original or "")
    except ValueError:
        return False
    if argv and argv[0] == "relay":
        argv = argv[1:]
    return bool(argv) and argv[0] in STDIN_VERBS


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--principal", required=True)
    ap.add_argument("--config", required=True)
    a = ap.parse_args()
    original = os.environ.get("SSH_ORIGINAL_COMMAND", "")
    stdin_text = "" if sys.stdin.isatty() or not _wants_stdin(original) else sys.stdin.read(64000)
    reply = handle(a.principal, a.config, original, stdin_text)
    print(json.dumps(reply, ensure_ascii=False))
    return 0 if reply.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
