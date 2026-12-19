"""A worker: runs on a host that is allowed to run agents (never the control host), pulls one task, runs the
executor command from ITS OWN config, and reports back. The control host only ever names an executor; it cannot
tell a worker what command to run.

    python -m relay.worker --config worker.json --once

worker.json:
  {"name": "pro",
   "control": ["ssh", "relay-air"],                      # argv prefix that reaches relay.gate as principal worker
   "executors": {"claude": {"argv": ["claude", "-p", "--output-format", "json"], "timeout_seconds": 1800}}}
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import shlex
import subprocess
import sys
import tempfile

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


def run_once(cfg: dict, call, workdir=None) -> dict:
    reply = call(["worker-next", "--executors", ",".join(sorted(cfg["executors"]))])
    if not reply.get("ok"):
        return {"did": "error", "error": reply.get("error")}
    brief = reply.get("brief")
    if not brief:
        return {"did": "idle"}
    ex = cfg["executors"].get(brief["executor"])
    if not ex:  # the control host named something this worker does not offer
        call(["worker-report", "--task", brief["task_id"], "--lease", brief["lease_id"], "--status", "failed"],
             "worker does not offer this executor")
        return {"did": "refused", "task": brief["task_id"]}
    rundir = pathlib.Path(workdir or tempfile.mkdtemp(prefix="relay-run-"))
    rundir.mkdir(parents=True, exist_ok=True)
    (rundir / "brief.json").write_text(json.dumps(brief, ensure_ascii=False, indent=2), encoding="utf8")
    saved = {k: os.environ.pop(k) for k in engine.SECRET_ENV if k in os.environ}
    try:
        runner.run(str(rundir), int(ex.get("timeout_seconds", 1800)), list(ex["argv"]))
    finally:
        os.environ.update(saved)
    ok, summary, session_ref = engine.read_run(str(rundir))
    args = ["worker-report", "--task", brief["task_id"], "--lease", brief["lease_id"],
            "--status", "done" if ok else "failed"]
    if session_ref:
        args += ["--session", str(session_ref)]
    rep = call(args, summary)
    return {"did": "ran", "task": brief["task_id"], "ok": ok, "reported": bool(rep.get("ok")), "rundir": str(rundir)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--once", action="store_true", required=True, help="run at most one task, then exit")
    a = ap.parse_args()
    cfg = json.loads(pathlib.Path(a.config).read_text(encoding="utf8"))
    print(json.dumps(run_once(cfg, ssh_transport(cfg["control"]))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
