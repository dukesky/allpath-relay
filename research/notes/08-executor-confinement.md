# 08 — Executor confinement with the macOS sandbox

Measured 2026-12-19 on the development Mac (Apple silicon, macOS 27.2.1), not on the always-on host (macOS 26).
Tools: `/usr/bin/sandbox-exec` (marked DEPRECATED in its man page, still working), Python 3.9.6 (Xcode) and
3.12 (python.org), Node 26.5.0 (Homebrew), Codex CLI 0.179.0 (npm package, ChatGPT sign-in), Claude Code 2.1.319
(native binary, plan sign-in in the login keychain). Code: `m1/relay/confine.py`; tests: `m1/tests/test_confine.py`.

Labels: **[M]** measured here (command run, result seen); **[I]** inference; **[NV]** not verified.

## Why

Executors start in a throwaway copy of a project's committed files and get no shell, because a shell under the
owner's account can read everything the owner can. Three things wait on confinement: running the project's check
command on an executor's changes, Codex as executor or reviewer (its own read-only sandbox still reads outside
the folder), and, later, a shell for executors.

## What the profile allows, and why

`confine.wrap(argv, workspace, read_only=(), tool_dirs=(), network=False, tmp=None, ...)` returns
`["/usr/bin/sandbox-exec", "-p", <profile>] + argv` and a fresh environment (PATH, HOME=`<tmp>/home`,
TMPDIR=`<tmp>/tmp/`, LANG, plus what the caller adds; nothing inherited). It raises `ConfinementUnavailable`
when not on macOS or when sandbox-exec is missing. The profile is `(deny default)` plus:

| Allowed | Why (measured unless marked) |
|---|---|
| read+exec `/System /usr /bin /sbin /private/etc /private/var/db/timezone`, `/dev/{null,zero,random,urandom,dtracehelper,fd}`, `/` itself | dyld, libc, Python's stdlib, `/bin/sh`, child processes |
| read+exec each `tool_dirs` entry (an interpreter prefix, `/opt/homebrew/Cellar`, a CLI binary) | the program itself; Homebrew Node needs Cellar and `opt` for its libraries |
| read-only `read_only` paths; links among them are allowed as links | OpenSSL config and CA file for Node; Codex's `auth.json` |
| read+write+exec workspace (or read-only with `writable=False`), the private `tmp`, `write` | the job; reviewers get `writable=False` |
| stat only on the folders above each allowed path, and on `/var`, `/tmp`, `/etc` | path lookup fails otherwise |
| fork/exec; signals and process info only within the same sandbox | `(deny default)` did **not** cover `process-info`: a confined process read another process's arguments via `kern.procargs2` until an explicit `(deny process-info*)` was added [M] |
| sysctl reads from a list without `kern.proc*` | Python and Node start-up |
| Mach: logger, notifications, user lookup (+ DNS/config/trust services with network) | start-up; name resolution |
| `extra_mach=TLS_MACH` (`com.apple.SecurityServer`) for Codex | Codex verifies TLS through the Security framework; without it: "TLS handshake or certificate validation failed" [M] |
| network `False` / `"https"` / `True` | off; TCP 443 + DNS 53 to any non-loopback host; anything |

Network by host name is impossible: `sandbox-exec` rejects `(remote ip "1.2.3.4:443")` and
`(remote ip "example.com:443")` with "host must be * or localhost in network address" [M]. Ports and the
loopback distinction are all a profile can express. Codex needs DNS over UDP 53 (it does not use the system
resolver socket only) [M].

## Probe results

| # | Probe (stand-in unless named) | Result |
|---|---|---|
| 1 | read/write/mkdir in workspace; private tempfile; child `python -c` | works [M] |
| 2 | read canary in another temp folder; via `/bin/cat` child; via `/bin/sh` child | EPERM [M] |
| 3 | read, list, stat canary folder under home; list home, `/Users`, `/Volumes` | EPERM [M] |
| 4 | symlink in workspace to home canary / to other temp folder; hard link attempt | EPERM; secret never read [M] |
| 5 | write into other temp folder, home folder, onto canary | EPERM; canary unchanged [M] |
| 6 | TCP to a local listener: network off / `True` / `"https"` | refused / connected / refused [M] |
| 7 | Unix socket outside (network off); `bind`+`listen` (network on) | refused / refused [M] |
| 8 | `python -m unittest discover` of a tiny project, network off (temp file, child process) | passes [M] |
| 9 | `kern.procargs2` of another process | denied after the explicit deny (readable before) [M] |
| 10 | nested `sandbox-exec` inside | fails ("sandbox_apply: Operation not permitted") [M] |
| 11 | `/usr/bin/python3` (xcrun shim) | fails: needs Xcode, xcrun caches, license state; use the real interpreter path [M] |
| 12 | Python stdout redirected to a file outside the allowed paths | output silently lost; fixed by pipes or `outputs=[file]` [M] |
| 13 | Codex `-s read-only` under the wrapper | its own sandbox fails to apply; the command then needs approval, `exec` rejects it [M] |
| 14 | Codex `-s danger-full-access -c approval_policy="never"`: `cat` canary (temp, home) | "Operation not permitted" [M] |
| 15 | same: read `inside.txt`, shell write, apply_patch edit (writable workspace) | all work [M] |
| 16 | same with `writable=False`: apply_patch, shell write | "Failed to write file", "operation not permitted" [M] |
| 17 | Codex shell: `wc -c "$CODEX_HOME/auth.json"` | readable (byte count only was printed) [M] |
| 18 | Claude `auth status` with no keychain allowance | `loggedIn: false` [M] |
| 19 | Claude with SecurityServer + read of the login keychain file + link to it at `$HOME/Library/Keychains/` + `USER` | `loggedIn: true`; dropping `USER`, the link or the file read each gave `false` (SecurityServer alone not tested) [M] |
| 20 | Claude `--restricted`: Read home canary (folder passed with `--add-dir`); Read a workspace link to it | refused; the sandbox also denied its stat [M] |
| 21 | Claude: Read `inside.txt`, Write a new file (`--permission-mode acceptEdits`) | works [M] |
| 22 | With SecurityServer only (no keychain file): `security list-keychains`, look-up of a missing item | only the system keychain listed; "not found" [M] |

Model calls: Codex 8 prompted runs (3 never connected while the network rules were being found, 5 answered);
Claude 4 prompted runs (2 failed before any model call, 2 answered). All prompts were about canary files.

## Recommended argv

`T` is a fresh private folder per run; `W` the throwaway workspace; run with `cwd=W`, stdin/stdout as pipes.

1. Project check command (network off):
   `wrap([<python prefix>/bin/python3.X, "-m", "unittest", "discover", "-s", "tests"], W,
   tool_dirs=python_tool_dirs(<python>))`. Other toolchains: add their install folder to `tool_dirs`.

2. Codex as a read-only reviewer (before the run: `T/home/.codex/auth.json` is a link to `<home>/.codex/auth.json`):
   `wrap([<node>, "<npm root>/@openai/codex/bin/codex.js", "exec", "--ephemeral", "--ignore-user-config",
   "--skip-git-repo-check", "-s", "danger-full-access", "-c", 'approval_policy="never"', "-"], W,
   writable=False, network="https", extra_mach=TLS_MACH, tmp=T, env={"CODEX_HOME": T + "/home/.codex"},
   tool_dirs=["/opt/homebrew/Cellar", "/opt/homebrew/opt", "<npm root>/@openai/codex"],
   read_only=["/opt/homebrew/etc/openssl@3/openssl.cnf", "/opt/homebrew/etc/openssl@3/cert.pem",
   "/opt/homebrew/etc/ca-certificates", "<home>/.codex/auth.json"])`. As an executor: the same with
   `writable=True`. `danger-full-access` is what makes our wrapper the only sandbox; Codex's own one cannot nest.

3. Claude Code (before the run: `T/home/Library/Keychains/login.keychain-db` is a link to the real file):
   `wrap([<home>/.local/share/claude/versions/<v>, "-p", "--model", "sonnet", "--output-format", "json",
   "--restricted", "--strict-mcp-config"], W, network="https", extra_mach=TLS_MACH, tmp=T,
   tool_dirs=["<that binary>"], read_only=["<home>/Library/Keychains/login.keychain-db"],
   env={"USER": "<account>", "CLAUDE_CODE_TMPDIR": T + "/tmp"})`. It works, but see the keychain point below;
   a long-lived token in the environment (`claude setup-token`) would avoid the keychain allowance [NV].

## What is still open or weak

- **Network on means the internet.** `"https"` allows TCP 443 and DNS to any address, so a confined program can
  send whatever it can read (workspace, its own credential) anywhere, and can tunnel over DNS. It also reaches
  port 443 on LAN and tailnet machines, including a service published with `tailscale serve` on 443 [I]. The
  loopback deny was tested only with a non-443 port [NV for 443].
- **The agent's own credential is inside.** Codex's shell can read `auth.json` [M]; Claude's process can read
  the login keychain file and ask the keychain server for items [M for its own item]. What else in the login
  keychain a confined program could read (other items' names, items that trust `/usr/bin/security`) was not
  probed [NV]; [I] item names are stored unencrypted in the file, and items trusting `/usr/bin/security` would
  be handed over without a prompt. With `--restricted` Claude has no shell, so only its own code uses this.
- **Codex token refresh** writes `auth.json`; through a read-only link that write fails. Whether a refresh
  inside the sandbox can leave the stored refresh token stale was not tested [NV].
- Codex reading its prompt from stdin (`-`) and writing its answer with `-o <file under the private temp folder>`: works under the wrapper [M, measured later the same day when the reviewer was wired in].
- Readable but not secret: all of `/opt/homebrew/Cellar`, `/private/etc`, hardware and host name via sysctl,
  user and group names, the existence (stat) of the folders above allowed paths.
- No CPU, memory, process-count or disk limits come from the profile; the caller's timeout is the only bound.
- `sandbox-exec` is deprecated; a macOS update could remove it. `wrap` then raises and nothing runs.
- Only the development Mac was measured; the profile needs re-measuring on any other macOS version [NV].
