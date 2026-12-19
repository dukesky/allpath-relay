#!/usr/bin/env python3
"""Read-only host preflight for the M0 preconditions.

Looks at permission bits, option flags and *names* of things. It never opens a credential file's contents,
never prints the value of any variable, key or token, makes no network request, and changes nothing.

Usage:  python3 preflight.py [--host-role air|pro] [--json out.json]

Works on Python 3.9+ with the standard library, so it can run on the server as it is.
"""
import argparse
import json
import os
import pathlib
import plistlib
import re
import shutil
import stat
import subprocess
import sys

SECRET_VARS = (
    "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN",
    "OPENAI_API_KEY", "CODEX_API_KEY", "GITHUB_TOKEN", "GH_TOKEN", "TELEGRAM_BOT_TOKEN",
)
RC_FILES = (".zshenv", ".zprofile", ".zshrc", ".bash_profile", ".bashrc", ".profile")
MIN_CLIENT_FOR_CREDENTIAL_HIDING = (2, 1, 341)  # per the security review; re-check against current docs

HOME = pathlib.Path.home()
findings = []


def add(level, area, message, **data):
    findings.append({"level": level, "area": area, "message": message, **data})


def mode_of(path):
    try:
        return stat.S_IMODE(path.lstat().st_mode)
    except OSError:
        return None


def others_can(mode, bit):
    return mode is not None and bool(mode & bit)


def run(cmd):
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        return out.returncode, (out.stdout or out.stderr).strip()
    except (OSError, subprocess.SubprocessError) as exc:
        return None, str(exc)


def check_home():
    m = mode_of(HOME)
    if m is None:
        return
    if others_can(m, stat.S_IROTH | stat.S_IXOTH):
        add("high", "home", f"home directory is mode {m:o}: other local accounts can list and enter it")
    else:
        add("ok", "home", f"home directory is mode {m:o}")
    exposed = []
    for child in sorted(HOME.iterdir()):
        cm = mode_of(child)
        if cm is not None and cm & stat.S_IROTH and not child.name.startswith(".Trash"):
            exposed.append(child.name)
    if exposed:
        add("info", "home", f"{len(exposed)} top-level entries are readable by other accounts",
            sample=exposed[:25])


def check_sensitive_paths():
    candidates = [
        ".ssh", ".ssh/authorized_keys", ".claude", ".claude/.credentials.json", ".claude/CLAUDE.md",
        ".codex", ".codex/auth.json", ".gitconfig", ".docker/config.json",
        "Projects/allpath-trading-agent/.env", "Projects/allpath-trading-agent/allpath-trade.db",
        "Projects/allpath-trading-agent/memory", "Projects/allpath-trading-agent/strategies",
        "allpath-ops", "Server",
    ]
    for rel in candidates:
        p = HOME / rel
        m = mode_of(p)
        if m is None:
            continue
        readable = bool(m & (stat.S_IROTH | stat.S_IRGRP))
        level = "medium" if readable else "ok"
        add(level, "paths", f"~/{rel} is mode {m:o}" + ("  (readable beyond the owner)" if readable else ""))


def check_environment():
    present = [v for v in SECRET_VARS if v in os.environ]
    if present:
        add("high", "env", "credential variables are set in this shell's environment (names only)", names=present)
    else:
        add("ok", "env", "no known credential variable is set in this environment")


def check_rc_files():
    pattern = re.compile(r"^\s*(?:export\s+)?(" + "|".join(SECRET_VARS) + r")\s*=")
    for name in RC_FILES:
        p = HOME / name
        try:
            lines = p.read_text(encoding="utf8", errors="replace").splitlines()
        except OSError:
            continue
        for n, line in enumerate(lines, 1):
            m = pattern.match(line)
            if m:
                fm = mode_of(p)
                exposed = " and the file is readable by other local accounts" if others_can(fm, stat.S_IROTH) else ""
                add("high", "rc", f"~/{name}:{n} assigns {m.group(1)} (value not read out); file mode {fm:o}{exposed}")


def check_launch_agents():
    d = HOME / "Library" / "LaunchAgents"
    if not d.is_dir():
        return
    for p in sorted(d.glob("*.plist")):
        try:
            with p.open("rb") as fh:
                pl = plistlib.load(fh)
        except Exception:  # unreadable or malformed plist: report and move on
            add("info", "launchd", f"{p.name}: could not be parsed")
            continue
        env = pl.get("EnvironmentVariables") or {}
        names = [k for k in env if k in SECRET_VARS]
        if names:
            add("high", "launchd", f"{p.name} sets credential variables in the plist (names only)", names=names)
        for key in ("StandardOutPath", "StandardErrorPath"):
            v = pl.get(key)
            if isinstance(v, str) and (v.startswith("/tmp/") or v.startswith("/private/tmp/")):
                add("medium", "launchd", f"{p.name} writes {key} under /tmp, which any local account can pre-create")
        own = any(tag in p.name.lower() for tag in ("allpath", "relay", os.environ.get("USER", "\0").lower()))
        if own and "ProcessType" not in pl:
            add("info", "launchd", f"{p.name} has no ProcessType (launchd applies light resource limits by default)")


def check_authorized_keys():
    p = HOME / ".ssh" / "authorized_keys"
    try:
        lines = [ln for ln in p.read_text(encoding="utf8", errors="replace").splitlines()
                 if ln.strip() and not ln.lstrip().startswith("#")]
    except OSError:
        return
    for ln in lines:
        m = re.search(r"(ssh-(?:ed25519|rsa)|ecdsa-[\w-]+|sk-[\w@.-]+)\s+\S+\s*(.*)$", ln)
        comment = (m.group(2).strip() if m else "") or "(no comment)"
        options = ln[: m.start()].strip() if m else ""
        restricted = "restrict" in options or "command=" in options
        add("ok" if restricted else "high", "ssh",
            f"authorized key '{comment}' is {'restricted' if restricted else 'UNRESTRICTED (full shell)'}",
            has_forced_command="command=" in options)


def check_client():
    exe = shutil.which("claude")
    if not exe:
        add("info", "client", "claude CLI not found on PATH")
        return
    code, out = run([exe, "--version"])
    m = re.search(r"(\d+)\.(\d+)\.(\d+)", out or "")
    if not m:
        add("info", "client", f"could not read claude version: {out[:80]!r}")
        return
    ver = tuple(int(x) for x in m.groups())
    older = ver < MIN_CLIENT_FOR_CREDENTIAL_HIDING
    add("medium" if older else "ok", "client",
        f"claude CLI {'.'.join(map(str, ver))} at {exe}"
        + (f" is older than {'.'.join(map(str, MIN_CLIENT_FOR_CREDENTIAL_HIDING))}" if older else ""))
    owner_writable = os.access(exe, os.W_OK)
    if owner_writable:
        add("info", "client", "the CLI binary is writable by this account (it can self-update); pin a copy for workers")


def check_host(role):
    code, out = run(["sw_vers", "-productVersion"])
    if code == 0:
        add("info", "host", f"macOS {out}")
    code, out = run(["sysctl", "-n", "hw.memsize"])
    if code == 0 and out.isdigit():
        add("info", "host", f"memory {int(out) / 2**30:.0f} GiB")
    usage = shutil.disk_usage(str(HOME))
    pct = 100 * usage.used / usage.total
    add("high" if pct > 90 else "medium" if pct > 80 else "ok", "host",
        f"volume holding the home directory is {pct:.0f}% used ({usage.free / 2**30:.0f} GiB free)")
    code, out = run(["fdesetup", "status"])
    if code == 0:
        add("info", "host", out.splitlines()[0])
    for name in ("allpath-experiment.log", "allpath-experiment.err"):
        p = pathlib.Path("/tmp") / name
        m = mode_of(p)
        if m is not None:
            add("medium" if m & stat.S_IROTH else "info", "host", f"/tmp/{name} exists, mode {m:o}")
    if role == "air":
        add("info", "host", "role=air: this host should run no tool-using agent and no repository code")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--host-role", choices=["air", "pro"], default="pro")
    ap.add_argument("--json", help="also write findings to this file")
    args = ap.parse_args()

    check_host(args.host_role)
    check_home()
    check_sensitive_paths()
    check_environment()
    check_rc_files()
    check_launch_agents()
    check_authorized_keys()
    check_client()

    order = {"high": 0, "medium": 1, "info": 2, "ok": 3}
    for f in sorted(findings, key=lambda f: (order[f["level"]], f["area"])):
        extra = {k: v for k, v in f.items() if k not in ("level", "area", "message")}
        print(f"[{f['level'].upper():<6}] {f['area']:<8} {f['message']}" + (f"  {extra}" if extra else ""))
    counts = {lvl: sum(f["level"] == lvl for f in findings) for lvl in order}
    print(f"\nsummary: {counts}")
    if args.json:
        pathlib.Path(args.json).write_text(json.dumps(findings, indent=2, ensure_ascii=False), encoding="utf8")
    return 1 if counts["high"] else 0


if __name__ == "__main__":
    sys.exit(main())
