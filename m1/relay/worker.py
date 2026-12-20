"""A worker: runs on a host that is allowed to run agents (never the control host), pulls one task, runs the
executor command from ITS OWN config, and reports back. The control host only ever names an executor; it cannot
tell a worker what command to run.

    python -m relay.worker --config worker.json --once

worker.json:
  {"name": "pro",
   "control": ["ssh", "relay-air"],                      # argv prefix that reaches relay.gate as principal worker
   "projects": {"sidecar": {"repo": "/path/to/checkout"}},   # optional, and known only to this worker
   "executors": {"claude": {"argv": ["claude", "-p", "--output-format", "json"],          # started with no files
                            "argv_in_tree": ["claude", "-p", "--output-format", "json"],  # started inside the copy
                            "timeout_seconds": 1800}}}

When the task's project has a "repo" here and the executor has "argv_in_tree", the executor starts inside a
throwaway copy of that repository's last commit: tracked text files only (no links, media, archives or very
large files). Files git ignores (.env, credentials, local databases) and uncommitted work are never in the copy.
Otherwise "argv" runs in an empty folder.

Started by a scheduler (--scheduled), the worker also needs in worker.json:
  "state_dir": "/path/it/owns",     # holds the day's count, a lock, and the latest run folders
  "max_runs_per_day": 30,           # required: after this many tasks in a local day it leaves tasks waiting
  "keep_runs": 50                   # optional: how many run folders to keep
An empty file named STOP in state_dir makes every scheduled start do nothing, without contacting the control host.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import pathlib
import shlex
import shutil
import subprocess
import sys
import tempfile
import time

from . import engine, runner


def ssh_transport(prefix: list):
    def call(args: list, stdin_text: str = "") -> dict:
        proc = subprocess.run(prefix + [" ".join(shlex.quote(a) for a in args)], input=stdin_text,
                              capture_output=True, text=True, timeout=60)
        try:
            return json.loads(proc.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            return {"ok": False, "error": "no JSON reply from the control host"}
    return call


MEDIA = {"png", "jpg", "jpeg", "gif", "webp", "bmp", "ico", "psd", "mp4", "mov", "webm", "mp3", "wav", "ogg", "zip",
         "gz", "tar", "7z", "pdf", "ttf", "otf", "woff", "woff2", "bin", "pt", "onnx", "parquet", "npy", "npz"}
MAX_FILE, MAX_TOTAL = 1_000_000, 300_000_000


def export_tree(repo: str, dest: pathlib.Path, max_file: int = MAX_FILE, max_total: int = MAX_TOTAL) -> bool:
    """Copies the last commit of repo into dest, reading git's object store directly (no checkout, no shell).

    Only ordinary files are written: links and submodules are left out, and so are media, archives and files
    over max_file bytes, which a text-reading agent cannot use and which can run to gigabytes. What was left
    out is listed in RELAY_VIEW.txt at the top of the copy. Returns False if the copy cannot be made or the
    remaining files exceed max_total bytes.
    """
    dest.mkdir(parents=True, exist_ok=True)
    try:
        ls = subprocess.run(["git", "-C", repo, "ls-tree", "-r", "-l", "-z", "HEAD"],
                            capture_output=True, timeout=120)
        if ls.returncode != 0:
            return False
        keep, skipped, total = [], [], 0
        for entry in ls.stdout.split(b"\0"):
            if not entry:
                continue
            meta, _, raw = entry.partition(b"\t")
            mode, kind, sha, size = meta.split()
            path = raw.decode("utf8", "surrogateescape")
            parts = pathlib.PurePosixPath(path).parts
            if path.startswith("/") or ".." in parts or not parts:
                return False
            ext = path.rsplit(".", 1)[-1].lower() if "." in parts[-1] else ""
            if kind != b"blob" or mode not in (b"100644", b"100755") or ext in MEDIA or int(size) > max_file:
                skipped.append(path)
                continue
            total += int(size)
            if total > max_total:
                return False
            keep.append((sha, int(size), path))
        cat = subprocess.Popen(["git", "-C", repo, "cat-file", "--batch"], stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        try:
            for sha, size, path in keep:
                cat.stdin.write(sha + b"\n")
                cat.stdin.flush()
                head = cat.stdout.readline().split()
                if len(head) != 3 or head[1] != b"blob" or int(head[2]) != size:
                    return False
                data = cat.stdout.read(size)
                cat.stdout.read(1)
                out = dest.joinpath(*pathlib.PurePosixPath(path).parts)
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(data)
        finally:
            cat.stdin.close()
            cat.wait(timeout=60)
    except (OSError, ValueError, subprocess.SubprocessError):
        return False
    if skipped:
        note = ["This folder is a read-only copy of the project's last commit.",
                "%d committed item(s) were left out of the copy (media, archives, links, files over %d bytes):"
                % (len(skipped), max_file)] + sorted(skipped)[:200]
        (dest / "RELAY_VIEW.txt").write_text("\n".join(note) + "\n", encoding="utf8", errors="replace")
    return True


def run_once(cfg: dict, call, workdir=None, started=None) -> dict:
    reply = call(["worker-next", "--executors", ",".join(sorted(cfg["executors"]))])
    if not reply.get("ok"):
        return {"did": "error", "error": reply.get("error")}
    brief = reply.get("brief")
    if not brief:
        return {"did": "idle"}
    if started:
        started()  # a task was handed over: it counts against the day's limit whatever happens next
    ex = cfg["executors"].get(brief["executor"])
    if not ex:  # the control host named something this worker does not offer
        call(["worker-report", "--task", brief["task_id"], "--lease", brief["lease_id"], "--status", "failed"],
             "worker does not offer this executor")
        return {"did": "refused", "task": brief["task_id"]}
    rundir = pathlib.Path(workdir or tempfile.mkdtemp(prefix="relay-run-"))
    rundir.mkdir(parents=True, exist_ok=True)
    (rundir / "brief.json").write_text(json.dumps(brief, ensure_ascii=False, indent=2), encoding="utf8")
    repo = (cfg.get("projects", {}).get(brief.get("project")) or {}).get("repo")
    argv, cwd, view = list(ex["argv"]), None, "none"
    if repo and ex.get("argv_in_tree"):
        cwd = rundir / "tree"
        if not export_tree(repo, cwd):
            shutil.rmtree(str(cwd), ignore_errors=True)
            call(["worker-report", "--task", brief["task_id"], "--lease", brief["lease_id"], "--status", "failed"],
                 "worker could not prepare the project's files")
            return {"did": "ran", "task": brief["task_id"], "ok": False, "reported": True, "view": "failed"}
        argv, view = list(ex["argv_in_tree"]), "tree"
    saved = {k: os.environ.pop(k) for k in engine.SECRET_ENV if k in os.environ}
    try:
        runner.run(str(rundir), int(ex.get("timeout_seconds", 1800)), argv, cwd)
    finally:
        os.environ.update(saved)
        if cwd:
            shutil.rmtree(str(cwd), ignore_errors=True)
    ok, summary, session_ref = engine.read_run(str(rundir))
    args = ["worker-report", "--task", brief["task_id"], "--lease", brief["lease_id"],
            "--status", "done" if ok else "failed"]
    if session_ref:
        args += ["--session", str(session_ref)]
    rep = call(args, summary)
    return {"did": "ran", "task": brief["task_id"], "ok": ok, "reported": bool(rep.get("ok")), "rundir": str(rundir),
            "view": view}


def run_guarded(cfg: dict, call, today=None) -> dict:
    """One scheduled start: at most one task, never two at once, never more than the day's limit."""
    try:
        state, cap = pathlib.Path(cfg["state_dir"]), int(cfg["max_runs_per_day"])
    except (KeyError, TypeError, ValueError):
        return {"did": "error", "error": "a scheduled worker needs state_dir and max_runs_per_day in its config"}
    state.mkdir(parents=True, exist_ok=True)
    if (state / "STOP").exists():
        return {"did": "stopped"}
    with open(str(state / "lock"), "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return {"did": "busy"}
        day, counts_path = today or time.strftime("%Y-%m-%d"), state / "runs-per-day.json"
        try:
            used = int(json.loads(counts_path.read_text(encoding="utf8")).get(day, 0))
        except (OSError, ValueError, AttributeError, TypeError):
            used = 0
        if used >= cap:
            return {"did": "capped", "day": day, "limit": cap}

        def started():
            counts_path.write_text(json.dumps({day: used + 1}), encoding="utf8")
        runs = state / "runs"
        out = run_once(cfg, call, runs / ("%s-%d" % (time.strftime("%Y%m%d-%H%M%S"), time.time_ns() % 10 ** 9)),
                       started)
        if runs.is_dir():
            for old in sorted(runs.iterdir())[:-max(1, int(cfg.get("keep_runs", 50)))]:
                shutil.rmtree(str(old), ignore_errors=True)
        return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--once", action="store_true", help="run at most one task, then exit")
    mode.add_argument("--scheduled", action="store_true",
                      help="as --once, for a scheduler: daily limit, stop file, no overlap, quiet when idle")
    a = ap.parse_args()
    cfg = json.loads(pathlib.Path(a.config).read_text(encoding="utf8"))
    call = ssh_transport(cfg["control"])
    out = run_guarded(cfg, call) if a.scheduled else run_once(cfg, call)
    if not (a.scheduled and out["did"] in ("idle", "stopped", "busy")):
        print(json.dumps(dict(out, at=time.strftime("%Y-%m-%dT%H:%M:%S%z"))), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
