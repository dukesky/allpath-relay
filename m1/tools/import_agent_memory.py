"""Turn a coding agent's own long-term memory files into PROPOSALS for relay's memory vault.

The agent keeps one Markdown file per memory under  <memory-root>/<slug>/memory/*.md , where <slug> is the
project folder's absolute path with every character other than a letter or digit replaced by "-". Each file has
front matter (`name`, `description`, and `type` either at the top level or under `metadata:`) followed by the body.
`MEMORY.md` in the same folder is an index and is skipped.

Nothing here writes the vault. The default prints a JSON report and writes nothing; `--emit-commands` prints one
JSON array per line, the arguments for relay's owner command line (`mem-add ...`), which a person sends over the
owner's own channel; `--mark-proposed` records in the state file what was sent. Every `mem-add` creates a
`proposed` item, inert until the owner confirms it.

HOLD-BACK SCREEN: before anything is proposed, a file whose name, title or body matches one of the patterns in
SCREEN below is held back and reported by file name and reason only. This screen is a convenience, NOT a
guarantee: it is a short list of regular expressions and will miss secrets that look like ordinary words, short
values, credentials split across lines, personal details that are not e-mail addresses, private names of people,
projects or machines, and anything written in a way the patterns do not anticipate. Read the proposals before
sending them.

Usage:
  python3 tools/import_agent_memory.py [--memory-root DIR] [--worker-config worker.json] [--state state.json]
                                       [--include-unmapped] [--emit-commands | --mark-proposed | --summary]
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import pathlib
import re
import sys

TYPE_MAP = {"feedback": "preference", "user": "fact", "project": "fact", "reference": "fact"}
TITLE_CAP = 60
BODY_CAP = 1500
CUT_MARKER = "\n\n[... cut at 1500 characters by the importer]"
INDEX_NAME = "MEMORY.md"

# What the hold-back screen looks for. Each entry: (reason reported, pattern). Read this list to know what is screened.
SCREEN = [
    ("ipv4", re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")),
    ("ssh_key", re.compile(r"\b(?:ssh-(?:ed25519|rsa|dss)|ecdsa-sha2-nistp\d+|sk-ssh-ed25519)\b")),
    ("private_key_block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("base64_run", re.compile(r"(?=[A-Za-z0-9+/]*\d)(?=[A-Za-z0-9+/]*[A-Za-z])[A-Za-z0-9+/]{40,}={0,2}")),
    ("hex_run", re.compile(r"\b[0-9a-fA-F]{32,}\b")),
    ("credential_value", re.compile(
        r"(?i)\b(?:password|passwd|passphrase|pwd|token|secret|api[ _-]?key|access[ _-]?key|client[ _-]?secret)"
        r"s?\b\s*(?:[:=]|\bis\b)\s*[\"']?[^\s\"']{4,}")),
    ("private_host", re.compile(r"(?i)\b[a-z0-9][a-z0-9.-]*\.ts\.net\b")),
    ("local_host", re.compile(r"(?i)\b[a-z0-9][a-z0-9.-]*\.local\b")),
    ("email", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")),
    ("home_path", re.compile(r"(?:/Users/|/home/|[A-Za-z]:\\Users\\)[^\s/\\]+")),
]


def slug_for(path: str) -> str:
    """The folder name the agent uses for a project at this absolute path."""
    return re.sub(r"[^A-Za-z0-9]", "-", path)


def screen(*texts) -> list:
    return [name for name, pat in SCREEN if any(pat.search(t or "") for t in texts)]


def _unquote(v: str) -> str:
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        v = v[1:-1]
    return v


def parse_note(text: str):
    """(meta, body) or None when there is no front matter. Handles `type` flat or under `metadata:`."""
    text = text.replace("\r\n", "\n")
    if not text.startswith("---\n"):
        return None
    head, sep, body = text[4:].partition("\n---")
    if not sep:
        return None
    body = body.split("\n", 1)[1] if "\n" in body else ""
    meta, parent, folded = {}, None, None
    for line in head.splitlines():
        if not line.strip():
            continue
        indented = line[:1] in (" ", "\t")
        if indented and folded:
            meta[folded] = (meta[folded] + " " + line.strip()).strip()
            continue
        k, colon, v = line.strip().partition(":")
        if not colon:
            continue
        k, v = k.strip(), v.strip()
        if indented and parent:
            meta.setdefault(k, _unquote(v))  # a top-level value wins over the nested one
            folded = None
            continue
        parent = k if not v else None
        if v in (">", "|", ">-", "|-"):
            meta[k], folded, parent = "", k, None
        else:
            folded = None
            if v:
                meta[k] = _unquote(v)
    return meta, body.strip()


def one_line(s: str, cap: int) -> str:
    s = " ".join(s.split())
    return s if len(s) <= cap else s[:cap - 3].rstrip() + "..."


def _load_projects(worker_config) -> dict:
    """slug -> project id, from the worker config's `projects` map."""
    if not worker_config:
        return {}
    cfg = json.loads(pathlib.Path(worker_config).expanduser().read_text(encoding="utf8"))
    out = {}
    for pid, spec in (cfg.get("projects") or {}).items():
        repo = (spec or {}).get("repo")
        if not repo:
            continue
        p = os.path.expanduser(repo).rstrip("/")
        for candidate in {p, os.path.realpath(p)}:
            out[slug_for(candidate)] = pid
    return out


def _state_key(slug: str, name: str) -> str:
    return hashlib.sha256((slug + "/" + name).encode("utf8")).hexdigest()[:24]


def collect(memory_root, worker_config=None, state=None, include_unmapped=False) -> dict:
    root = pathlib.Path(memory_root).expanduser()
    projects = _load_projects(worker_config)
    state = state or {}
    proposals, held, skipped = [], [], {}

    def skip(why):
        skipped[why] = skipped.get(why, 0) + 1

    folders = sorted(d for d in root.iterdir() if (d / "memory").is_dir()) if root.is_dir() else []
    for folder in folders:
        pid = projects.get(folder.name)
        for path in sorted((folder / "memory").glob("*.md")):
            if path.name == INDEX_NAME:
                skip("index")
                continue
            try:
                parsed = parse_note(path.read_text(encoding="utf8"))
            except (OSError, UnicodeDecodeError):
                parsed = None
            if parsed is None:
                skip("unreadable")
                continue
            meta, body = parsed
            kind = (meta.get("type") or "").strip().lower()
            if kind not in TYPE_MAP:
                skip("unknown_type")
                continue
            if not body:
                skip("empty")
                continue
            if kind == "user":
                scope = "global"
            elif pid:
                scope = "project:" + pid
            elif include_unmapped:
                scope = "global"
            else:
                skip("unmapped")
                continue
            title = one_line(meta.get("description") or meta.get("name") or path.stem, TITLE_CAP)
            reasons = screen(path.name, title, body, meta.get("name", ""), meta.get("description", ""))
            if reasons:
                shown = path.name if not screen(path.name) else "<file name withheld>"
                held.append({"file": shown, "reason": reasons})
                continue
            if len(body) > BODY_CAP:
                body = body[:BODY_CAP] + CUT_MARKER
            day = datetime.date.fromtimestamp(path.stat().st_mtime).isoformat()
            item = {"file": path.name, "folder": pid or "unmapped", "scope": scope, "type": TYPE_MAP[kind],
                    "title": title, "body": body, "source": "imported:claude-code-memory %s %s" % (path.name, day)}
            digest = hashlib.sha256(json.dumps([item[k] for k in ("scope", "type", "title", "body")],
                                               ensure_ascii=False).encode("utf8")).hexdigest()
            key = _state_key(folder.name, path.name)
            if state.get(key) == digest:
                skip("already_proposed")
                continue
            item["key"], item["hash"] = key, digest
            proposals.append(item)
    return {"proposals": proposals, "held_back": held, "skipped": skipped}


def command_for(p: dict) -> list:
    # `--opt=value` keeps a value that starts with "-" from being read as an option.
    return ["mem-add", "--type=" + p["type"], "--scope=" + p["scope"], "--title=" + p["title"],
            "--body=" + p["body"], "--source=" + p["source"]]


def summary(rep: dict) -> dict:
    by_scope, by_type, from_unmapped = {}, {}, 0
    for p in rep["proposals"]:
        by_scope[p["scope"]] = by_scope.get(p["scope"], 0) + 1
        by_type[p["type"]] = by_type.get(p["type"], 0) + 1
        from_unmapped += p["folder"] == "unmapped"
    return {"proposals": len(rep["proposals"]), "proposals_by_scope": by_scope, "proposals_by_type": by_type,
            "from_unmapped_folders": from_unmapped, "held_back": len(rep["held_back"]), "skipped": rep["skipped"]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="import_agent_memory", description=__doc__.split("\n\n")[0])
    ap.add_argument("--memory-root", default="~/.claude/projects")
    ap.add_argument("--worker-config", help="worker.json; its `projects` map a project id to {\"repo\": path}")
    ap.add_argument("--state", help="JSON file remembering what was already proposed, by content hash")
    ap.add_argument("--include-unmapped", action="store_true", help="propose memory from unmapped folders as global")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--emit-commands", action="store_true", help="print one mem-add argument list per line")
    mode.add_argument("--mark-proposed", action="store_true", help="record the current proposals as sent")
    mode.add_argument("--summary", action="store_true", help="print counts only")
    a = ap.parse_args(argv)

    state_path = pathlib.Path(a.state).expanduser() if a.state else None
    state = json.loads(state_path.read_text(encoding="utf8")) if state_path and state_path.exists() else {}
    rep = collect(a.memory_root, a.worker_config, state, a.include_unmapped)

    if a.emit_commands:
        for p in rep["proposals"]:
            print(json.dumps(command_for(p), ensure_ascii=False))
        for h in rep["held_back"]:
            print("held back: %s (%s)" % (h["file"], ", ".join(h["reason"])), file=sys.stderr)
    elif a.mark_proposed:
        if not state_path:
            ap.error("--mark-proposed needs --state")
        for p in rep["proposals"]:
            state[p["key"]] = p["hash"]
        tmp = state_path.with_name(state_path.name + ".tmp")
        tmp.write_text(json.dumps(state, indent=1, sort_keys=True), encoding="utf8")
        os.replace(str(tmp), str(state_path))
        print(json.dumps({"marked": len(rep["proposals"])}))
    elif a.summary:
        print(json.dumps(summary(rep), ensure_ascii=False, indent=2))
    else:
        out = dict(rep, proposals=[{k: v for k, v in p.items() if k != "key"} for p in rep["proposals"]])
        print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
