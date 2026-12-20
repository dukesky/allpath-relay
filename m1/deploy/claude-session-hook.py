#!/usr/bin/python3
"""Tells relay that a Claude Code session ended in one of the worker's projects, so the assistant's digest can
show work that relay did not start (the digest field "elsewhere").

Runs on the worker's machine as a Claude Code hook. Hook behaviour and input fields were taken from the hooks
reference, https://code.claude.com/docs/en/hooks (sections "Common input fields", "SessionEnd", "Stop"):
  - every event gets session_id, transcript_path, cwd and hook_event_name as JSON on standard input;
  - SessionEnd also gets reason (clear, resume, logout, prompt_input_exit, other); it cannot block anything, and
    by default all SessionEnd hooks share a 1.5-second budget, which a per-hook "timeout" (seconds) raises up to
    60, hence "timeout": 12 in the snippet below;
  - Stop also gets last_assistant_message (it fires after every reply, not once per session).

Register it in the worker machine's user settings (~/.claude/settings.json):

    {"hooks": {"SessionEnd": [{"hooks": [{"type": "command", "timeout": 12,
        "command": "/usr/bin/python3 <home>/relay-worker/app/claude-session-hook.py"}]}]}}

What it sends: project id, source "claude-code", the session id, and an empty note. Only if the worker's config
has "session_notes": {"include_last_message": true} does it also send the first 300 characters of the session's
final assistant message. Nothing else from the session leaves the machine.

Which sessions: only those whose cwd is the repo of a project in the worker's config, or a folder inside it.
Sessions anywhere else are never reported. relay's own executor runs are not reported either: the worker starts
them in a throwaway folder (a temporary directory, or a run folder under state_dir), never in a configured repo,
and with the owner's settings ignored; the cwd rule below, plus an explicit skip of state_dir, enforces it anyway.

It never disturbs the session: one transport call of at most ~10 seconds in all, every error swallowed, nothing
printed, exit code always 0.

Config: $RELAY_WORKER_CONFIG, else ~/relay-worker/worker.json ("control" is the argv prefix that reaches the
gate as principal worker; "projects" maps a project id to {"repo": "<path>"}). Standard library only.
"""
import json
import os
import re
import shlex
import subprocess
import sys
import time

SOURCE = "claude-code"
MAX_LAST = 300
MAX_INPUT = 1000000
TAIL_BYTES = 4000000
SESSION = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,99}$")


def _inside(path, root):
    return path == root or path.startswith(root.rstrip(os.sep) + os.sep)


def project_for(cwd, cfg):
    """The configured project whose repo holds cwd (the deepest one), or None."""
    if not isinstance(cwd, str) or not cwd:
        return None
    here = os.path.realpath(cwd)
    state = cfg.get("state_dir")
    if isinstance(state, str) and state and _inside(here, os.path.realpath(state)):
        return None   # relay's own run folders
    best, depth = None, -1
    for pid, meta in (cfg.get("projects") or {}).items():
        repo = meta.get("repo") if isinstance(meta, dict) else None
        if not isinstance(repo, str) or not repo:
            continue
        root = os.path.realpath(repo)
        if _inside(here, root) and len(root) > depth:
            best, depth = pid, len(root)
    return best


def _text_of(entry):
    if not isinstance(entry, dict) or entry.get("type") != "assistant" or entry.get("isSidechain"):
        return ""
    msg = entry.get("message")
    content = msg.get("content") if isinstance(msg, dict) else None
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(b["text"] for b in content
                         if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str))
    return ""


def last_message(hook):
    """The session's final assistant text: Stop carries it; otherwise the newest main-thread assistant text in the
    transcript (JSONL, one entry per line; text lives in message.content[] blocks of type "text")."""
    if isinstance(hook.get("last_assistant_message"), str):
        return hook["last_assistant_message"].strip()[:MAX_LAST]
    path = hook.get("transcript_path")
    if not isinstance(path, str) or not path:
        return ""
    with open(os.path.expanduser(path), "rb") as fh:
        fh.seek(0, os.SEEK_END)
        fh.seek(max(0, fh.tell() - TAIL_BYTES))
        lines = fh.read().decode("utf8", "replace").splitlines()
    for line in reversed(lines):
        try:
            text = _text_of(json.loads(line)).strip()
        except ValueError:
            continue
        if text:
            return text[:MAX_LAST]
    return ""


def send(prefix, args, stdin_text, timeout):
    """Same transport as relay.worker.ssh_transport: argv prefix plus one shell-quoted request line."""
    subprocess.run(list(prefix) + [" ".join(shlex.quote(a) for a in args)], input=stdin_text or "", text=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout)


def run(stdin, environ):
    started = time.time()
    budget = float(environ.get("RELAY_HOOK_BUDGET", "10"))
    hook = json.loads(stdin.read(MAX_INPUT) or "null")
    if not isinstance(hook, dict):
        return
    path = environ.get("RELAY_WORKER_CONFIG") or os.path.join(os.path.expanduser("~"), "relay-worker", "worker.json")
    with open(path, encoding="utf8") as fh:
        cfg = json.load(fh)
    project = project_for(hook.get("cwd"), cfg)
    prefix = cfg.get("control")
    if not project or not isinstance(prefix, list) or not prefix:
        return
    args = ["note", "--project", project, "--source", SOURCE]
    sid = hook.get("session_id")
    if isinstance(sid, str) and SESSION.match(sid):
        args += ["--session", sid]
    text = ""
    if (cfg.get("session_notes") or {}).get("include_last_message") is True:
        try:
            text = last_message(hook)
        except (OSError, ValueError):
            text = ""
    send(prefix, args, text, max(1.0, budget - (time.time() - started)))


def main():
    try:
        sys.stderr = open(os.devnull, "w")   # nothing reaches the session, not even a traceback
        run(sys.stdin, os.environ)
    except BaseException:  # noqa: B902 - by design: a hook must never disturb the session
        pass
    return 0


if __name__ == "__main__":
    try:
        main()
    finally:
        os._exit(0)
