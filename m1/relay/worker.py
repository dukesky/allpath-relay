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

An executor with "mode": "write" (and "argv_in_tree") may change files in the copy. Afterwards the worker itself
works out what changed and makes it the new local branch relay/<task id> on top of the copied commit, without
touching the checkout's files, index, HEAD or current branch, and without running anything from the repository
(see relay.workspace). Optional limits: "max_changed_files" (200), "max_changed_bytes" (5 MB), "max_file_bytes".

A project may name a check:  "projects": {"sidecar": {"repo": "...", "check": {"argv": ["/abs/python3", "-m",
"unittest"], "cwd": "sub/folder", "timeout_seconds": 300, "tool_dirs": ["/abs/install/prefix"]}}}. After a write
task makes a branch, the worker runs it against the new commit in a clean copy, inside the macOS sandbox with no
network and no access outside the copy (relay.confine), and never unconfined. A check that fails with the change
but passes on the base commit fails the task; the branch is kept either way.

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

from . import engine, review, runner, workspace


def ssh_transport(prefix: list):
    def call(args: list, stdin_text: str = "") -> dict:
        proc = subprocess.run(prefix + [" ".join(shlex.quote(a) for a in args)], input=stdin_text,
                              capture_output=True, text=True, timeout=60)
        try:
            return json.loads(proc.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            return {"ok": False, "error": "no JSON reply from the control host"}
    return call


MEDIA, MAX_FILE, MAX_TOTAL = workspace.MEDIA, workspace.MAX_FILE, workspace.MAX_TOTAL
export_tree = workspace.export_tree  # kept here so existing callers keep working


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
    if ex.get("mode") == "write":
        return run_write(cfg, call, brief, ex, rundir, repo)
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


def run_write(cfg: dict, call, brief: dict, ex: dict, rundir: pathlib.Path, repo) -> dict:
    """Write mode: the executor works in a copy of one commit; what it changed becomes the new local branch
    relay/<task id> on top of that commit, made by the worker itself. The real checkout is never touched and
    nothing from the repository is run. The report starts with what the worker saw, then the executor's claim.
    """
    tid = brief["task_id"]
    out = {"did": "ran", "task": tid, "ok": False, "reported": False, "rundir": str(rundir), "view": "write",
           "branch": None, "modified": 0, "added": 0, "deleted": 0, "refused": 0, "checks": "none", "review": "none"}
    facts = {"project": brief.get("project"), "branch": None, "checks": "none run"}
    second = ""   # the reviewer's text, if a second agent read the change

    def report(ok: bool, text: str, session_ref=None) -> dict:
        args = ["worker-report", "--task", tid, "--lease", brief["lease_id"], "--status", "done" if ok else "failed"]
        if session_ref:
            args += ["--session", str(session_ref)]
        if out["review"] in ("approve", "concerns", "unclear"):
            args += ["--reviewed-by", str(ex["review_by"]), "--verdict", out["review"]]
        workspace.record(rundir, facts)
        out.update(ok=ok, reported=bool(call(args, text).get("ok")))
        return out

    if not repo:
        return report(False, "this worker has no folder for the project")
    if not ex.get("argv_in_tree"):
        return report(False, "this executor has no command for working inside the project's files")
    branch = workspace.branch_name(tid)
    if not branch:
        return report(False, "the task id cannot be used as a branch name")
    max_file = int(ex.get("max_file_bytes", workspace.MAX_FILE))
    tree, manifest = rundir / "tree", {}
    base = workspace.resolve_base(repo)
    if not base or not export_tree(repo, tree, max_file, rev=base, manifest=manifest):
        shutil.rmtree(str(tree), ignore_errors=True)
        return report(False, "worker could not prepare the project's files")
    facts["base"] = base
    saved = {k: os.environ.pop(k) for k in engine.SECRET_ENV if k in os.environ}
    try:
        runner.run(str(rundir), int(ex.get("timeout_seconds", 1800)), list(ex["argv_in_tree"]), tree)
    finally:
        os.environ.update(saved)
    try:
        changes = workspace.scan_changes(tree, manifest, max_file)
    except OSError as exc:
        changes, facts["problem"] = None, "could not read the executor's copy (%s)" % exc.__class__.__name__
    finally:
        shutil.rmtree(str(tree), ignore_errors=True)
    ok, summary, session_ref = engine.read_run(str(rundir))
    if changes is not None:
        facts["changes"] = changes
        out.update({k: len(changes[k]) for k in ("modified", "added", "deleted", "refused")})
        count = len(changes["modified"]) + len(changes["added"]) + len(changes["deleted"])
        size = sum(len(v) for v in changes["changed"].values())
        max_files = int(ex.get("max_changed_files", workspace.MAX_CHANGED_FILES))
        max_bytes = int(ex.get("max_changed_bytes", workspace.MAX_CHANGED_BYTES))
        if count > max_files:
            facts["problem"] = "%d files changed, over the limit of %d" % (count, max_files)
        elif size > max_bytes:
            facts["problem"] = "%d bytes changed, over the limit of %d" % (size, max_bytes)
        elif count:
            message = "relay task %s\n\nexecutor: %s; worker: %s; base: %s\nNot reviewed and not tested.\n" % (
                tid, brief.get("executor"), cfg.get("name"), base)
            try:
                made = workspace.make_branch(repo, base, branch, changes, manifest["files"], rundir, message)
                facts.update(branch=branch, commit=made["commit"], shortstat=made["shortstat"])
                spec = (cfg.get("projects", {}).get(brief.get("project")) or {}).get("check")
                checked = workspace.run_confined_checks(repo, base, made["commit"], spec, rundir, max_file)
                facts["checks"], out["checks"] = checked["line"], checked["state"]
                if checked["state"] == "failed":
                    facts["problem_after"] = "the project's check fails with this change"
                if ex.get("review_by"):
                    if checked["state"] == "failed":
                        seen = {"state": "not-run", "line": "not run (the check failed)", "text": ""}
                    else:
                        seen = review.run((cfg.get("reviewers") or {}).get(ex["review_by"]), str(ex["review_by"]),
                                          repo, base, made["commit"], brief, workspace.observed_block(facts),
                                          summary, rundir, max_file)
                    facts["review"], out["review"], second = seen["line"], seen["state"], seen["text"]
            except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
                facts["problem"] = "could not make the branch: %s" % exc
    out["branch"] = facts["branch"]
    text = workspace.observed_block(facts)
    if second:
        text += "\n%s\n%s" % (workspace.REVIEW_HEADER % ex["review_by"], second)
    text += "\n%s\n%s" % (workspace.CLAIM_HEADER, summary)
    return report(ok and not facts.get("problem") and not facts.get("problem_after"), text, session_ref)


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
