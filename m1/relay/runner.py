"""Runs one executor command for one attempt and records how it ended.

    python -m relay.runner <rundir> <timeout_seconds> <argv...>

The brief is fed on standard input; nothing from the task is ever placed on a command line or through a shell.
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import time


def run(rundir: str, timeout: int, argv: list, cwd=None) -> dict:
    """Output and the exit record always go to rundir; cwd is where the command itself starts (rundir by default)."""
    p = pathlib.Path(rundir)
    brief = (p / "brief.json").read_bytes()
    started, timed_out, code = time.time(), False, None
    try:
        with open(p / "stdout.txt", "wb") as out, open(p / "stderr.txt", "wb") as err:
            proc = subprocess.run(argv, input=brief, stdout=out, stderr=err, timeout=timeout, cwd=str(cwd or p))
            code = proc.returncode
    except subprocess.TimeoutExpired:
        timed_out = True
    except OSError as exc:
        (p / "stderr.txt").write_text("could not start: %s" % exc, encoding="utf8")
        code = 127
    info = {"returncode": code, "timed_out": timed_out, "seconds": round(time.time() - started, 2)}
    tmp = p / "exit.json.tmp"
    tmp.write_text(json.dumps(info), encoding="utf8")
    tmp.replace(p / "exit.json")
    return info


if __name__ == "__main__":
    run(sys.argv[1], int(sys.argv[2]), sys.argv[3:])
