"""Shared helpers for the probe scripts (answer key only)."""
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

HERE = os.path.dirname(os.path.abspath(__file__))
CASES = os.path.normpath(os.path.join(HERE, "..", "..", "cases"))
PY = sys.executable


def artifact(case):
    return os.path.join(CASES, case, "artifact")


def use(case):
    """Put the case's artifact directory first on sys.path and return it."""
    path = artifact(case)
    sys.path.insert(0, path)
    return path


def copy_artifact(case):
    """Copy the artifact into a fresh temp dir (so probes never touch cases/)."""
    tmp = tempfile.mkdtemp(prefix="probe-%s-" % case)
    dst = os.path.join(tmp, "artifact")
    shutil.copytree(artifact(case), dst, ignore=shutil.ignore_patterns("__pycache__"))
    return dst


def run_unittest(directory, module):
    """Run ``python -m unittest module`` in ``directory``; returns (ok, last line)."""
    proc = subprocess.run([PY, "-m", "unittest", "-q", module], cwd=directory,
                          capture_output=True, text=True)
    tail = [ln for ln in (proc.stderr or "").strip().splitlines() if ln.strip()]
    return proc.returncode == 0, (tail[-1] if tail else "")


def header(title):
    print("=" * 72)
    print(title)
    print("=" * 72)
