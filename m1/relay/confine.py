"""Confines a command with the macOS sandbox (`/usr/bin/sandbox-exec`) before relay starts it.

    argv, env = wrap([python, "-m", "unittest"], workspace, tool_dirs=python_tool_dirs())
    subprocess.run(argv, env=env, cwd=workspace, capture_output=True)

The profile starts from `(deny default)` and allows exactly this (every path is resolved with realpath first; the
sandbox checks the resolved path, so a link placed inside the workspace that points elsewhere stays blocked):

* read and execute: SYSTEM_READ (/System, /usr, /bin, /sbin, /private/etc, timezone data), the device nodes in
  SYSTEM_DEVICES, and every folder or file in `tool_dirs` (an interpreter's or a CLI's install folder);
* read and execute only (no write): the workspace when `writable=False`;
* read only: every path in `read_only`;
* read and execute, no write: every folder in `read_exec` (installed dependencies: a virtualenv, node_modules);
* read and write (and execute): the workspace (unless `writable=False`), the private temp folder `tmp` (made
  fresh when not given) and every path in `write`;
* write only (no read): the files in `outputs`, for callers that redirect stdout/stderr to a file;
* stat only (no contents, no listing) of each folder above an allowed path, so that path lookups work;
* processes: fork and exec (exec only from the paths above); signals and process information only within the
  same sandbox, so other programs' arguments (which can hold tokens) are not readable;
* sysctl reads from the list in SYSTEM_SYSCTL (no kern.proc*), POSIX semaphores, the notification shared
  memory page, and the Mach services in SYSTEM_MACH (logging, user lookup, notifications) plus `extra_mach`;
* network, by `network`:
    False   (default) nothing: no TCP/UDP, no Unix-domain socket, no DNS;
    "https" outbound TCP to port 443 and DNS (UDP/TCP 53, the system resolver socket) on any host, not loopback;
    True    any outbound connection, loopback included.
  No inbound connections and no listening sockets in any mode. A profile can name a remote host only as `*` or
  `localhost` (checked: sandbox-exec refuses an IP or a name), so "https" means port 443 on the whole internet,
  including this machine's LAN and tailnet addresses.

Everything else is denied, in particular: reading anything under /Users (every home folder) or /Volumes that is
not listed above, other temp folders, /Applications, /Library (keychains included) and /opt, writing anywhere
else, other Mach services (keychain, pasteboard, launch services, other apps), Apple events. The confinement is
inherited by every child process and cannot be lifted from inside. macOS does not allow a sandbox inside a
sandbox: a confined program that tries to apply its own (Codex's, for example) fails.

Fails closed: if this is not macOS or sandbox-exec is missing, `wrap` raises ConfinementUnavailable.

Two practical points, both measured: run interpreters by their real path (the /usr/bin/python3 shim goes
through xcrun, which needs the whole developer folder; see `python_tool_dirs`), and give a confined Python
program pipes or `outputs` for stdout/stderr: a file outside the allowed paths cannot be examined, and Python
then drops its output silently.
"""
from __future__ import annotations

import os
import sys
import tempfile

SANDBOX = "/usr/bin/sandbox-exec"

# Measured on macOS 27 with Python 3.9 and 3.12, Node 26 and the Codex and Claude Code CLIs (see
# research/notes/08-executor-confinement.md).
SYSTEM_READ = ("/System", "/usr", "/bin", "/sbin", "/private/etc", "/private/var/db/timezone")
SYSTEM_DEVICES = ("/dev/null", "/dev/zero", "/dev/random", "/dev/urandom", "/dev/dtracehelper")
SYSTEM_LINKS = ("/var", "/tmp", "/etc")  # top-level links: a path that goes through one must be stat-able
SYSTEM_MACH = (
    "com.apple.system.logger",
    "com.apple.logd",
    "com.apple.system.notification_center",
    "com.apple.system.opendirectoryd.libinfo",
)
NETWORK_MACH = (
    "com.apple.dnssd.service",
    "com.apple.SystemConfiguration.configd",
    "com.apple.SystemConfiguration.DNSConfiguration",
    "com.apple.networkd",
    "com.apple.trustd",
    "com.apple.trustd.agent",
)
# Certificate checks through the Security framework (Codex, Go and Swift programs) need the keychain server.
# Without read access to a keychain file it sees only the system keychain's search entry; see the note.
TLS_MACH = ("com.apple.SecurityServer",)
# Not kern.proc* / kern.procargs*: those describe other processes.
SYSTEM_SYSCTL = tuple('(sysctl-name-prefix "%s")' % p for p in (
    "hw.", "machdep.", "vm.", "sysctl.", "security.mac.", "kern.os", "net.", "kern.ipc.")) + tuple(
    '(sysctl-name "%s")' % n for n in (
        "kern.version", "kern.hostname", "kern.maxfilesperproc", "kern.argmax", "kern.usrstack64", "kern.ngroups",
        "kern.secure_kernel", "kern.boottime", "kern.clockrate", "kern.maxproc", "kern.bootargs",
        "kern.iossupportversion"))
BASE_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"
_TOO_BROAD = ("/", "/Users", "/Volumes", "/private", "/private/var", "/private/tmp", "/private/var/folders",
              "/Library", "/Applications", "/opt", "/opt/homebrew", "/System", "/usr")


def too_broad(path) -> bool:
    """Whether a path (resolved first) is too broad to grant: the root, a top-level system folder, a home folder."""
    p = _real(path)
    return p in _TOO_BROAD or os.path.dirname(p) == "/Users"


class ConfinementUnavailable(RuntimeError):
    """The sandbox cannot be applied here; the caller must not run the command unconfined."""


def available() -> bool:
    return sys.platform == "darwin" and os.access(SANDBOX, os.X_OK)


def can_apply() -> bool:
    """Whether a sandbox can be applied from here. False inside another sandbox (macOS allows no nesting), which
    is how tests that need one know to skip when the suite itself is being run confined."""
    if not available():
        return False
    import subprocess
    try:
        return subprocess.run([SANDBOX, "-p", "(version 1)(allow default)", "/usr/bin/true"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def python_tool_dirs(executable=None) -> list:
    """The folder a Python interpreter needs: its installation prefix (a framework version folder on macOS)."""
    exe = os.path.realpath(executable or sys.executable)
    return [os.path.dirname(os.path.dirname(exe))]


def _q(path: str) -> str:
    if any(c in path for c in '"\\\n\r\0'):
        raise ValueError("unsupported character in path: %r" % path)
    return '"%s"' % path


def _real(path) -> str:
    return os.path.realpath(os.path.abspath(os.path.expanduser(str(path))))


def _links(paths) -> list:
    """The unresolved spelling of each given path that is a link: a link must itself be readable to follow it."""
    out = []
    for p in paths:
        a = os.path.abspath(os.path.expanduser(str(p)))
        for _ in range(16):
            if not os.path.islink(a):
                break
            out.append(a)
            a = os.path.abspath(os.path.join(os.path.dirname(a), os.readlink(a)))
    return out


def _ancestors(path: str) -> list:
    out, p = [], os.path.dirname(path)
    while p and p != "/":
        out.append(p)
        p = os.path.dirname(p)
    out.append("/")
    return out


def profile(workspace: str, tmp: str, read_only=(), tool_dirs=(), network=False, extra_mach=(), write=(),
            outputs=(), links=(), writable=True, read_exec=()) -> str:
    """The profile text. All paths must already be absolute and resolved (wrap does that)."""
    if network not in (False, None, True, "https"):
        raise ValueError("network must be False, True or 'https'")
    rw = ([workspace] if writable else []) + [tmp] + list(write)
    ro = list(read_only) + ([] if writable else [workspace])
    rx = list(SYSTEM_READ) + list(tool_dirs) + list(read_exec)
    meta = sorted({a for p in rw + ro + rx + list(links) + list(outputs) for a in _ancestors(p)}
                  | set(SYSTEM_LINKS))

    def sub(paths):
        return " ".join("(subpath %s)" % _q(p) for p in paths)

    def lit(paths):
        return " ".join("(literal %s)" % _q(p) for p in paths)

    def mach(names):
        return " ".join("(global-name %s)" % _q(n) for n in names)

    lines = [
        "(version 1)",
        "(deny default)",
        "(allow process-fork)",
        "(allow process-exec* %s %s %s)" % (sub(rx), sub([workspace]), sub(rw)),
        "(allow file-read* %s %s %s)" % (sub(rx), sub(ro), sub(rw)),
        "(allow file-read* %s (subpath \"/dev/fd\") (literal \"/\"))" % lit(SYSTEM_DEVICES),
        "(allow file-read-metadata %s)" % lit(meta),
        "(allow file-write* %s)" % sub(rw),
        "(allow file-write-data (literal \"/dev/null\") (literal \"/dev/dtracehelper\"))",
        "(allow file-ioctl (literal \"/dev/dtracehelper\"))",
        "(allow signal (target same-sandbox))",
        # process-info is not covered by (deny default) on this macOS (measured): it must be denied explicitly.
        "(deny process-info*)",
        "(allow process-info* (target same-sandbox))",
        "(allow sysctl-read %s)" % " ".join(SYSTEM_SYSCTL),
        "(allow ipc-posix-sem)",
        "(allow ipc-posix-shm-read* (ipc-posix-name \"apple.shm.notification_center\"))",
        "(allow mach-lookup %s)" % mach(tuple(SYSTEM_MACH) + tuple(extra_mach)),
    ]
    if links:
        lines.append("(allow file-read* %s)" % lit(links))
    if outputs:
        lines.append("(allow file-read-metadata file-write-data %s)" % lit(outputs))
    if network:
        remote = '(remote ip "*:*")' if network is True else \
            '(remote tcp "*:443") (remote udp "*:53") (remote tcp "*:53")'
        lines += [
            "(allow network-outbound %s)" % remote,
            "(allow network-outbound (literal \"/private/var/run/mDNSResponder\"))",
            "(allow system-socket)",
            "(allow mach-lookup %s)" % mach(NETWORK_MACH),
        ]
        if network == "https":
            lines.append("(deny network-outbound (remote ip \"localhost:*\"))")
    return "\n".join(lines) + "\n"


def wrap(argv, workspace, read_only=(), tool_dirs=(), network=False, tmp=None, env=None, extra_mach=(), write=(),
         outputs=(), writable=True, read_exec=()):
    """Returns (confined_argv, environment). Raises ConfinementUnavailable rather than ever running unconfined.

    Start the result with cwd=workspace. The environment is built from scratch (nothing is inherited from the
    caller): PATH (each tool folder's bin, then the system's), HOME=<tmp>/home, TMPDIR=<tmp>/tmp/ (some tools
    refuse a config folder under TMPDIR, so the two are kept apart), LANG, plus `env`. `read_exec` folders are
    readable and executable like `tool_dirs` but are not put on PATH.
    """
    if not available():
        raise ConfinementUnavailable("sandbox-exec is not available; refusing to run unconfined")
    if not argv:
        raise ValueError("empty command")
    ws = _real(workspace)
    if not os.path.isdir(ws):
        raise ValueError("workspace is not a folder: %s" % workspace)
    for p in [ws] + list(read_only) + list(tool_dirs) + list(write) + list(read_exec):
        if too_broad(p):
            raise ValueError("path is too broad to allow: %s" % _real(p))
    t = _real(tmp) if tmp else _real(tempfile.mkdtemp(prefix="relay-confine-"))
    if too_broad(t):
        raise ValueError("tmp is too broad: %s" % t)
    os.makedirs(t + "/home", exist_ok=True)
    os.makedirs(t + "/tmp", exist_ok=True)
    tools = [_real(d) for d in tool_dirs]
    text = profile(ws, t, [_real(p) for p in read_only], tools, network, extra_mach, [_real(p) for p in write],
                   [_real(o) for o in outputs], _links(list(read_only) + list(tool_dirs) + list(read_exec)), writable,
                   [_real(d) for d in read_exec])
    bins = [d + "/bin" for d in tools if os.path.isdir(d + "/bin")]
    out_env = {"PATH": ":".join(bins + [BASE_PATH]), "HOME": t + "/home", "TMPDIR": t + "/tmp/",
               "LANG": "en_US.UTF-8"}
    out_env.update(env or {})
    return [SANDBOX, "-p", text] + [str(a) for a in argv], out_env


def main(args=None) -> int:
    """Debug helper: python -m relay.confine <workspace> [--net|--https] [--ro] [--tool DIR]... [--read PATH]... -- argv

    Prints the profile to stderr when CONFINE_PRINT is set.
    """
    import subprocess
    args = list(sys.argv[1:] if args is None else args)
    if "--" not in args or args[0] == "--":
        print(main.__doc__, file=sys.stderr)
        return 2
    i = args.index("--")
    opts, cmd = args[:i], args[i + 1:]
    tools = [opts[k + 1] for k, o in enumerate(opts) if o == "--tool"]
    ro = [opts[k + 1] for k, o in enumerate(opts) if o == "--read"]
    net = True if "--net" in opts else ("https" if "--https" in opts else False)
    argv, env = wrap(cmd, opts[0], read_only=ro, tool_dirs=tools, network=net, writable="--ro" not in opts)
    if os.environ.get("CONFINE_PRINT"):
        print(argv[2], file=sys.stderr)
    return subprocess.call(argv, env=env, cwd=_real(opts[0]))


if __name__ == "__main__":
    sys.exit(main())
