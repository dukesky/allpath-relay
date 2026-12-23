"""The throwaway copy an executor works in, and, in write mode, turning what it changed into a new local branch.

The copy holds the ordinary text files of one commit. After the executor stops, the worker compares the copy
with what it wrote, file by file, and makes a commit in the real repository's object store without touching its
working files, index, HEAD, current branch, config or hooks. The only lasting effect on the repository is new
objects and one new branch, relay/<task id>, which this module creates only if it does not exist and moves only
from the commit it last put there, in a later round of the same task. Nothing from the repository is run: no
tests, no build, no install, no hooks, no filters.
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import re
import shutil
import signal
import stat
import subprocess
import time

from . import confine

MEDIA = {"png", "jpg", "jpeg", "gif", "webp", "bmp", "ico", "psd", "mp4", "mov", "webm", "mp3", "wav", "ogg", "zip",
         "gz", "tar", "7z", "pdf", "ttf", "otf", "woff", "woff2", "bin", "pt", "onnx", "parquet", "npy", "npz"}
MAX_FILE, MAX_TOTAL = 1_000_000, 300_000_000
MAX_CHANGED_FILES, MAX_CHANGED_BYTES = 200, 5_000_000
VIEW_NOTE = "RELAY_VIEW.txt"
IDENTITY = {"GIT_AUTHOR_NAME": "relay executor", "GIT_AUTHOR_EMAIL": "relay@invalid",
            "GIT_COMMITTER_NAME": "relay executor", "GIT_COMMITTER_EMAIL": "relay@invalid"}
# Settings that would otherwise let the repository's own config run a program during plumbing commands.
SAFE_GIT = ["-c", "core.hooksPath=" + os.devnull, "-c", "core.fsmonitor=false", "-c", "commit.gpgSign=false",
            "-c", "core.splitIndex=false", "-c", "index.threads=1"]
OBSERVED_HEADER = "[observed by the worker]"
CLAIM_HEADER = "---- the executor's own account (not checked) ----"
REVIEW_HEADER = "---- a second agent's review (%s; an opinion, not a check) ----"
# Changed paths a reviewer should look at twice: they change how git, CI or tooling behave, not just content.
ATTENTION = re.compile(r"(^|/)(\.gitattributes|\.gitmodules|\.gitignore|\.pre-commit-config\.yaml)$|"
                       r"^(\.github|\.husky|\.githooks|\.circleci)/")
_BRANCH_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")


def export_tree(repo: str, dest: pathlib.Path, max_file: int = MAX_FILE, max_total: int = MAX_TOTAL,
                rev: str = "HEAD", manifest=None) -> bool:
    """Copies commit rev of repo into dest, reading git's object store directly (no checkout, no shell).

    Only ordinary files are written: links and submodules are left out, and so are media, archives and files
    over max_file bytes, which a text-reading agent cannot use and which can run to gigabytes. What was left
    out is listed in RELAY_VIEW.txt at the top of the copy. Returns False if the copy cannot be made or the
    remaining files exceed max_total bytes. When manifest is a dict it receives "files": path -> (mode, blob
    sha, size) for every file written, and "left_out": the set of tracked paths that were not.
    """
    dest.mkdir(parents=True, exist_ok=True)
    files, left_out = {}, set()
    try:
        ls = subprocess.run(["git", "-C", repo, "ls-tree", "-r", "-l", "-z", rev],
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
                left_out.add(path)
                continue
            total += int(size)
            if total > max_total:
                return False
            keep.append((sha, int(size), path))
            files[path] = (mode.decode(), sha.decode(), int(size))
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
            cat.stdout.close()
    except (OSError, ValueError, subprocess.SubprocessError):
        return False
    if skipped:
        note = ["This folder is a read-only copy of the project's last commit.",
                "%d committed item(s) were left out of the copy (media, archives, links, files over %d bytes):"
                % (len(skipped), max_file)] + sorted(skipped)[:200]
        (dest / VIEW_NOTE).write_text("\n".join(note) + "\n", encoding="utf8", errors="replace")
    if manifest is not None:
        manifest["files"], manifest["left_out"] = files, left_out
    return True


def branch_name(task_id: str):
    """relay/<task id>, or None if the id (which comes from the control host) is not plainly safe as a ref name."""
    return "relay/" + task_id if isinstance(task_id, str) and _BRANCH_ID.fullmatch(task_id) else None


def _git_env() -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(IDENTITY, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0")
    return env


def _git(repo: str, args: list, env: dict, stdin: bytes = b"") -> bytes:
    proc = subprocess.run(["git", "-C", repo] + SAFE_GIT + args, input=stdin, capture_output=True, env=env,
                          timeout=120)
    if proc.returncode != 0:
        raise RuntimeError("git %s failed: %s" % (args[0], proc.stderr.decode("utf8", "replace").strip()[:300]))
    return proc.stdout


def resolve_base(repo: str):
    """The commit sha HEAD points at now, or None."""
    try:
        out = _git(repo, ["rev-parse", "--verify", "--quiet", "HEAD^{commit}"], _git_env()).decode().strip()
    except (OSError, RuntimeError, subprocess.SubprocessError):
        return None
    return out if re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", out) else None


def continue_from(repo: str, base: str, task_ids: list):
    """Where a redo starts: (base, parent, branch) for the newest earlier attempt whose branch is still here, or
    (base, base, None) if there is none. parent is that branch's tip, so the redo builds on what the owner read; base
    becomes the commit both share, so checks, review and report still cover the whole change. Once the branch has
    been merged into HEAD, both are HEAD."""
    for tid in task_ids or []:
        branch = branch_name(tid)
        if not branch:
            continue
        try:
            tip = _git(repo, ["rev-parse", "--verify", "--quiet", "refs/heads/%s^{commit}" % branch], _git_env())
            tip = tip.decode().strip()
            shared = _git(repo, ["merge-base", base, tip], _git_env()).decode().strip()
        except (OSError, RuntimeError, subprocess.SubprocessError):
            continue
        return (base, base, branch) if shared == tip else (shared, tip, branch)
    return base, base, None


def _blob_sha(data: bytes, like: str) -> str:
    algo = hashlib.sha256 if len(like) == 64 else hashlib.sha1
    return algo(b"blob %d\0" % len(data) + data).hexdigest()


def _bad_name(path: str):
    if any(ord(c) < 32 or ord(c) == 127 for c in path):
        return "control characters in the name"
    try:
        path.encode("utf8")
    except UnicodeEncodeError:
        return "the name is not valid UTF-8"
    return None


def _collides(path: str, left_out: set) -> bool:
    if path in left_out:
        return True
    parts = path.split("/")
    if any("/".join(parts[:i]) in left_out for i in range(1, len(parts))):
        return True
    return any(lo.startswith(path + "/") for lo in left_out)


def scan_changes(tree: pathlib.Path, manifest: dict, max_file: int = MAX_FILE) -> dict:
    """Compares the copy with what was written into it. Reads every file through directory handles that never
    follow a link, so a file swapped for a link after the executor stopped is refused, not read through.

    Returns {"changed": {path: bytes} (modified and added), "deleted": [paths], "modified": [...], "added": [...],
    "refused": [(path, reason)]}. Content is read once here; the commit is made from these bytes.
    """
    files, left_out = manifest["files"], manifest["left_out"]
    changed, modified, added, refused, seen, shielded = {}, [], [], [], set(), []
    nofollow = getattr(os, "O_NOFOLLOW", 0)

    def walk(dir_fd: int, prefix: str):
        with os.scandir(dir_fd) as it:
            entries = sorted(it, key=lambda e: e.name)
        for e in entries:
            rel = prefix + e.name
            if not prefix and e.name == VIEW_NOTE:
                seen.add(rel)
                continue
            if e.name.lower() == ".git":
                refused.append((rel, "inside a .git folder"))
                shielded.append(rel)
                continue
            bad = _bad_name(rel)
            if bad:
                refused.append((rel, bad))
                shielded.append(rel)
                continue
            st = os.stat(e.name, dir_fd=dir_fd, follow_symlinks=False)
            if stat.S_ISLNK(st.st_mode):
                refused.append((rel, "symbolic link"))
                shielded.append(rel)
                continue
            if stat.S_ISDIR(st.st_mode):
                try:
                    sub = os.open(e.name, os.O_RDONLY | os.O_DIRECTORY | nofollow, dir_fd=dir_fd)
                except OSError:
                    refused.append((rel, "could not be read"))
                    shielded.append(rel)
                    continue
                try:
                    walk(sub, rel + "/")
                finally:
                    os.close(sub)
                continue
            seen.add(rel)
            if not stat.S_ISREG(st.st_mode):
                refused.append((rel, "not an ordinary file"))
                continue
            if rel not in files and _collides(rel, left_out):
                refused.append((rel, "same path as a committed item left out of the copy"))
                continue
            try:
                fd = os.open(e.name, os.O_RDONLY | nofollow | getattr(os, "O_NONBLOCK", 0), dir_fd=dir_fd)
            except OSError:
                refused.append((rel, "could not be read"))
                continue
            try:
                if not stat.S_ISREG(os.fstat(fd).st_mode):
                    refused.append((rel, "not an ordinary file"))
                    continue
                chunks, size = [], 0
                while size <= max_file:
                    chunk = os.read(fd, 1 << 20)
                    if not chunk:
                        break
                    chunks.append(chunk)
                    size += len(chunk)
            finally:
                os.close(fd)
            if size > max_file:
                refused.append((rel, "over %d bytes" % max_file))
                continue
            data = b"".join(chunks)
            if rel in files:
                _, sha, old_size = files[rel]
                if len(data) != old_size or _blob_sha(data, sha) != sha:
                    changed[rel] = data
                    modified.append(rel)
            else:
                changed[rel] = data
                added.append(rel)

    root = os.open(str(tree), os.O_RDONLY | os.O_DIRECTORY | nofollow)
    try:
        walk(root, "")
    finally:
        os.close(root)
    deleted = [p for p in sorted(files) if p not in seen and not any(p == s or p.startswith(s + "/") for s in shielded)]
    return {"changed": changed, "modified": modified, "added": added, "deleted": deleted, "refused": refused}


def _commit(repo: str, parent: str, changes: dict, files: dict, rundir: pathlib.Path, message: str, env: dict) -> str:
    """Writes the changes as one commit whose parent is parent, through a temporary index inside rundir that
    starts from parent's tree, so every committed item left out of the copy is carried over unchanged."""
    _git(repo, ["read-tree", parent], env)
    cacheinfo = []
    for path in sorted(changes["changed"]):
        sha = _git(repo, ["hash-object", "-w", "--no-filters", "--stdin"], env, changes["changed"][path])
        mode = files[path][0] if path in files else "100644"
        cacheinfo += ["--cacheinfo", "%s,%s,%s" % (mode, sha.decode().strip(), path)]
    if changes["deleted"]:
        _git(repo, ["update-index", "--force-remove", "--"] + list(changes["deleted"]), env)
    if cacheinfo:
        _git(repo, ["update-index", "--add"] + cacheinfo, env)
    tree = _git(repo, ["write-tree"], env).decode().strip()
    commit = _git(repo, ["commit-tree", "--no-gpg-sign", tree, "-p", parent], env, message.encode("utf8"))
    return commit.decode().strip()


def _shortstat(repo: str, base: str, commit: str, env: dict) -> str:
    return _git(repo, ["diff", "--shortstat", "--no-ext-diff", "--no-textconv", "--no-renames", base, commit],
                env).decode().strip() or "no line changes"


def make_branch(repo: str, base: str, branch: str, changes: dict, files: dict, rundir: pathlib.Path,
                message: str, parent=None) -> dict:
    """Writes the changes as one commit whose parent is base (or parent, for a redo) and creates branch pointing at it.

    Uses a temporary index inside rundir that starts from the parent, so every committed item left out of the copy
    is carried over unchanged. Only plumbing commands are used, with hooks, fsmonitor and signing switched off
    and no content filters; the branch is created only if it does not exist yet. Returns {"commit", "shortstat"}.
    """
    env = dict(_git_env(), GIT_INDEX_FILE=str(rundir / "relay-index"))
    commit = _commit(repo, parent or base, changes, files, rundir, message, env)
    _git(repo, ["update-ref", "-m", "relay: new branch", "refs/heads/" + branch, commit, ""], env)
    return {"commit": commit, "shortstat": _shortstat(repo, base, commit, env)}


def advance_branch(repo: str, base: str, parent: str, branch: str, changes: dict, files: dict,
                   rundir: pathlib.Path, message: str, round_no: int) -> dict:
    """A later round: writes the changes as one commit on top of parent (the previous round's commit) and moves
    branch from parent to it, as one compare-and-swap. If the branch no longer points at parent (someone else
    moved or deleted it), nothing is moved and RuntimeError is raised. The shortstat is against base, the commit
    the task started from. Returns {"commit", "shortstat"}.
    """
    env = dict(_git_env(), GIT_INDEX_FILE=str(rundir / "relay-index"))
    commit = _commit(repo, parent, changes, files, rundir, message, env)
    _git(repo, ["update-ref", "-m", "relay: round %d" % round_no, "refs/heads/" + branch, commit, parent], env)
    return {"commit": commit, "shortstat": _shortstat(repo, base, commit, env)}


def changed_paths(repo: str, base: str, commit: str) -> dict:
    """What differs between base and commit, path by path: {"modified", "added", "deleted"}."""
    raw = _git(repo, ["diff", "--name-status", "--no-renames", "--no-ext-diff", "--no-textconv", "-z", base, commit],
               _git_env()).split(b"\0")
    out = {"modified": [], "added": [], "deleted": []}
    for status, path in zip(raw[0::2], raw[1::2]):
        kind = {b"A": "added", b"D": "deleted"}.get(status[:1], "modified")
        out[kind].append(path.decode("utf8", "surrogateescape"))
    return out


def confined_run(argv: list, env: dict, cwd: str, timeout: int, stdin: bytes = None) -> dict:
    """Runs an already-confined command with pipes, kills its whole process group afterwards, and returns
    {"out": bytes (stdout and stderr together), "exit", "timed_out", "seconds"}."""
    started = time.time()
    proc = subprocess.Popen(argv, env=env, cwd=cwd, stdin=subprocess.DEVNULL if stdin is None else subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
    timed_out = False
    try:
        out, _ = proc.communicate(stdin, timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
    finally:
        try:  # whatever it started dies with it
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            pass
    if timed_out:
        out, _ = proc.communicate()
    return {"out": out or b"", "exit": proc.returncode, "timed_out": timed_out,
            "seconds": round(time.time() - started, 1)}


def diff_text(repo: str, base: str, commit: str) -> str:
    """The change as a unified diff, made without the repository's own diff drivers."""
    return _git(repo, ["diff", "--no-ext-diff", "--no-textconv", "--no-renames", base, commit],
                _git_env()).decode("utf8", "replace")


_ENV_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
# Names that usually hold a secret: a check's output goes back to the executor and into the report.
_SECRET_NAME = re.compile(r"(^|_)(TOKEN|SECRET|PASSWORD|PASSWD|API_?KEY|PRIVATE_?KEY|CREDENTIALS?|AUTH)(_|$)", re.I)
_RESERVED_ENV = {"HOME", "TMPDIR"}
# Cache folders tools keep inside an install folder; left out of a dependency overlay so a fresh one is made in
# the copy (an existing one would be linked read-only and the tool would fail writing to it).
CHECK_MAX_FILE = 50_000_000  # the most a check spec's max_file_bytes may raise the per-file limit of its copy
DEP_CACHES = {".cache", ".vite", ".vite-temp", ".vitest", ".turbo", ".parcel-cache", ".eslintcache"}


def check_spec_problem(spec: dict, repo: str = None):
    """Why a check spec cannot be run as given, or None. The spec is
    {"argv": [absolute program, ...], "cwd": "sub/folder", "timeout_seconds": n, "tool_dirs": [absolute folder],
     "deps": {"path/in/copy": "/absolute/existing/folder"}, "env": {"NAME": "plain string"},
     "max_file_bytes": n (default: the executor copy's limit; files over it are left out of the check's copy)}.
    Each deps folder appears in the copy at its path, its entries readable and executable but not writable
    (see _link_deps).
    """
    argv = spec.get("argv")
    if not isinstance(argv, list) or not argv or not all(isinstance(a, str) for a in argv) \
            or not os.path.isabs(argv[0]):
        return "the check needs an absolute program path"
    try:
        if int(spec.get("timeout_seconds", 300)) <= 0:
            return "timeout_seconds must be positive"
    except (TypeError, ValueError):
        return "timeout_seconds must be a number"
    try:
        if not 0 < int(spec.get("max_file_bytes", MAX_FILE)) <= CHECK_MAX_FILE:
            return "max_file_bytes must be between 1 and %d" % CHECK_MAX_FILE
    except (TypeError, ValueError):
        return "max_file_bytes must be a number"
    tools = spec.get("tool_dirs") or []
    if not isinstance(tools, list) or not all(isinstance(t, str) and os.path.isabs(t) for t in tools):
        return "tool_dirs must be a list of absolute paths"
    for t in tools:
        if not os.path.exists(t) or confine.too_broad(t):
            return "tool folder missing or too broad: %s" % t
    deps = spec.get("deps") or {}
    if not isinstance(deps, dict):
        return "deps must map a path in the copy to a folder"
    home_repo = os.path.realpath(repo) if repo else None
    rels = []
    for rel, target in deps.items():
        if not isinstance(rel, str) or not isinstance(target, str):
            return "deps must map a path in the copy to a folder"
        parts = pathlib.PurePosixPath(rel).parts
        if not parts or rel.startswith("/") or ".." in parts or "." in rel.split("/") \
                or any(x.lower() == ".git" for x in parts) or "\\" in rel or _bad_name(rel):
            return "a dependency's path in the copy must be relative, without '..' or .git: %r" % rel
        real = os.path.realpath(target)
        if not os.path.isabs(target) or not os.path.isdir(real):
            return "a dependency folder must be an absolute path to an existing folder: %s" % target
        if confine.too_broad(real):
            return "a dependency folder is too broad to allow: %s" % target
        if ".git" in real.lower().split("/") or os.path.lexists(os.path.join(real, ".git")) or (home_repo and (
                home_repo == real or home_repo.startswith(real.rstrip("/") + "/"))):
            return "a dependency folder may not be a checkout or hold the project: %s" % target
        rels.append("/".join(parts))
    for a in rels:
        if any(b != a and b.startswith(a + "/") for b in rels):
            return "dependency paths in the copy may not be nested: %s" % a
    env = spec.get("env") or {}
    if not isinstance(env, dict):
        return "env must map names to plain strings"
    for k, v in env.items():
        if not isinstance(k, str) or not _ENV_NAME.fullmatch(k) or not isinstance(v, str) or "\0" in v:
            return "env must map names to plain strings"
        if k in _RESERVED_ENV:
            return "env may not set %s (it points into the private temp folder)" % k
        if _SECRET_NAME.search(k):
            return "env may not carry a secret (%s): the check's output is shown to the executor" % k
    return None


def _link_deps(copy: pathlib.Path, deps: dict, repo: str) -> list:
    """Makes each dependency folder appear in the copy, and returns the real folders to grant read and execute.

    The path in the copy becomes a real folder holding one link per entry of the dependency folder (one level
    deeper for @scope folders), so a tool can still write its caches there (Vite writes into node_modules)
    while the installed files themselves stay read-only; cache folders already there (DEP_CACHES) are left
    out. A link in the dependency folder that points into the
    project's own checkout (a workspace package: node_modules/@org/pkg -> ../../packages/pkg) is pointed at the
    same path in the copy instead, so the commit's version is tested; links pointing anywhere else are kept as
    they are, and the sandbox refuses them unless that place is granted too.
    """
    real_deps = {rel: os.path.realpath(t) for rel, t in deps.items()}
    granted = sorted(set(real_deps.values()))
    home = os.path.realpath(repo)

    def under(path: str, root: str) -> bool:
        return path == root or path.startswith(root.rstrip("/") + "/")

    def target(src: str) -> str:
        if not os.path.islink(src):
            return src
        t = os.path.realpath(src)
        if under(t, home) and not any(under(t, g) for g in granted):
            return str(copy.joinpath(*pathlib.PurePath(os.path.relpath(t, home)).parts))
        return src

    def overlay(place: pathlib.Path, real: str, depth: int):
        place.mkdir()
        for name in sorted(os.listdir(real)):
            if name in DEP_CACHES:
                continue
            src = os.path.join(real, name)
            if depth == 0 and name.startswith("@") and os.path.isdir(src) and not os.path.islink(src):
                overlay(place / name, src, 1)
            else:
                os.symlink(target(src), str(place / name))

    for rel, real in sorted(real_deps.items()):
        place = copy.joinpath(*pathlib.PurePosixPath(rel).parts)
        if os.path.lexists(str(place)):
            raise FileExistsError("the commit already has %s" % rel)
        place.parent.mkdir(parents=True, exist_ok=True)
        overlay(place, real, 0)
    return granted


def _run_check(repo: str, rev: str, spec: dict, rundir: pathlib.Path, name: str, max_file: int) -> dict:
    """One confined run of the check in a clean copy of rev. Output goes to <rundir>/<name>-output.txt."""
    copy, tmp = rundir / name, rundir / (name + "-tmp")
    try:
        if not export_tree(repo, copy, max_file, rev=rev):
            return {"ran": False, "why": "could not copy the commit"}
        sub = pathlib.PurePosixPath(spec.get("cwd") or ".")
        cwd = copy.joinpath(*sub.parts)
        if sub.is_absolute() or ".." in sub.parts or not cwd.is_dir():
            return {"ran": False, "why": "the check's folder is not inside the project"}
        try:
            deps = _link_deps(copy, spec.get("deps") or {}, repo)
        except FileExistsError:
            return {"ran": False, "why": "a dependency path is already in the commit"}
        argv = [str(a) for a in spec["argv"]]
        tmp.mkdir(parents=True, exist_ok=True)
        tools = spec.get("tool_dirs") or confine.python_tool_dirs(argv[0])
        timeout = int(spec.get("timeout_seconds", 300))
        argv, env = confine.wrap(argv, copy, tool_dirs=tools, network=False, tmp=str(tmp), read_exec=deps,
                                 env=dict(spec.get("env") or {}))
        res = confined_run(argv, env, str(cwd), timeout)
        (rundir / (name + "-output.txt")).write_bytes(res["out"][-200_000:])
        return {"ran": True, "exit": res["exit"], "timed_out": res["timed_out"], "timeout": timeout,
                "seconds": res["seconds"]}
    except (confine.ConfinementUnavailable, OSError, ValueError, KeyError, IndexError,
            subprocess.SubprocessError) as exc:
        return {"ran": False, "why": "confinement is not available on this machine"
                if isinstance(exc, confine.ConfinementUnavailable) else "the check could not be started (%s)"
                % exc.__class__.__name__}
    finally:
        shutil.rmtree(str(copy), ignore_errors=True)  # removes the links, never what they point to
        shutil.rmtree(str(tmp), ignore_errors=True)


def run_confined_checks(repo: str, base: str, commit: str, spec, rundir: pathlib.Path,
                        max_file: int = MAX_FILE) -> dict:
    """Runs the project's check command against the new commit: in a clean copy of that commit (not the
    executor's copy), inside the sandbox of relay.confine, with no network and nothing readable or writable
    outside the copy except the spec's tool folders and dependency folders (read and execute only). Never runs
    unconfined. If it fails, the same check is run on the base commit, to tell a failure the change caused from
    one that was already there.

    Returns {"state": "none" | "not-run" | "passed" | "failed" | "failed-before", "line": text for the report}.
    """
    if not spec:
        return {"state": "none", "line": "none run"}
    problem = check_spec_problem(spec, repo) if isinstance(spec, dict) else "the check must be an object"
    if problem:
        return {"state": "not-run", "line": "not run (%s)" % problem}
    max_file = int(spec.get("max_file_bytes", max_file))
    new = _run_check(repo, commit, spec, rundir, "check", max_file)
    if not new["ran"]:
        return {"state": "not-run", "line": "not run (%s)" % new["why"]}
    how = "timed out after %ds" % new["timeout"] if new["timed_out"] else "exit %s" % new["exit"]
    where = "confined, no network, %.1fs" % new["seconds"]
    if new["exit"] == 0 and not new["timed_out"]:
        return {"state": "passed", "line": "passed (%s; %s)" % (how, where)}
    old = _run_check(repo, base, spec, rundir, "check-base", max_file)
    if old["ran"] and old["exit"] == 0 and not old["timed_out"]:
        return {"state": "failed", "line": "FAILED (%s; %s); the same check passes on the base commit" % (how, where)}
    if old["ran"]:
        return {"state": "failed-before", "line": "FAILED (%s; %s); it also fails on the base commit, so this change "
                "did not cause it" % (how, where)}
    return {"state": "failed", "line": "FAILED (%s; %s); the base commit could not be checked" % (how, where)}


def _listing(items: list, limit: int = 8) -> str:
    shown = [(p if len(p) <= 80 else p[:77] + "...") for p in items[:limit]]
    return ", ".join(shown) + (" and %d more" % (len(items) - limit) if len(items) > limit else "")


def observed_block(facts: dict) -> str:
    """The facts the worker itself saw, written first so they survive the control host's truncation."""
    lines = [OBSERVED_HEADER, "project: %s" % facts.get("project")]
    if facts.get("base"):
        lines.append("base: %s" % facts["base"][:7])
    if facts.get("continues"):
        lines.append("continues: %s" % facts["continues"])
    ch = facts.get("changes")
    if ch and not (ch["modified"] or ch["added"] or ch["deleted"]):
        lines.append("files: no files changed")
    elif ch:
        lines.append("files: %d modified, %d added, %d deleted"
                     % (len(ch["modified"]), len(ch["added"]), len(ch["deleted"])))
    lines.append("branch: %s" % (facts["branch"] + " (local, not pushed)" if facts.get("branch") else "none"))
    if facts.get("shortstat"):
        lines.append("diff: %s" % facts["shortstat"])
    if facts.get("problem"):
        lines.append("no branch: %s" % facts["problem"])
    if ch and ch["refused"]:
        lines.append("refused (%d, not in any branch): %s" % (len(ch["refused"]), _listing(
            ["%s (%s)" % (p, why) for p, why in ch["refused"]])))
    if ch:
        touchy = [p for p in ch["modified"] + ch["added"] + ch["deleted"] if ATTENTION.search(p)]
        if touchy:
            lines.append("look closely: %s" % _listing(touchy))
    if facts.get("rounds"):
        lines.append("rounds: %s" % facts["rounds"])
        lines.extend(facts.get("round_lines") or [])
    lines.append("checks: %s" % facts.get("checks", "none run"))
    if facts.get("review"):
        lines.append("review: %s" % facts["review"])
    return "\n".join(lines)


def record(rundir: pathlib.Path, facts: dict) -> None:
    """Keeps the full lists in the run folder; the report only has room for the first few."""
    ch = facts.get("changes") or {}
    out = {k: v for k, v in facts.items() if k != "changes"}
    out.update({k: ch.get(k, []) for k in ("modified", "added", "deleted", "refused")})
    (rundir / "workspace.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf8")
