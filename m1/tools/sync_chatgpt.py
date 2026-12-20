"""Bring relay up to date with the owner's ChatGPT: its project list and its memory summary.

relay cannot read ChatGPT. Someone with the owner's consent reads it (the owner, or an agent in the owner's own
browser, read-only) and writes an INVENTORY file:

    {"read_at": "2026-12-20T11:30-08:00",
     "projects": ["Dairy", "科学育儿", ...],                       # every project name in the sidebar
     "memory_sections": [{"title": "家庭与 …", "text": "…"}, ...]}  # the sections of the memory summary

This tool compares it with what relay already holds and makes a PLAN; with --apply it carries the plan out.

  * A new project name becomes a project with home "chatgpt": the read-only executor answers its questions from
    relay's memory, changes become a hand-off, the write executor is excluded, tier cap R1, visible to the
    assistant. Its alias is its own name, and only when that name is distinctive and collides with no other
    project's words. Projects are never removed: a name that is gone is reported.
  * A memory section that is new or whose text changed becomes a confirmed `fact` (a record, it steers
    nothing), and the item it replaces is retired. Sentences with money amounts are dropped first.
  * WORK SCREEN: a project name or section that matches the owner's work patterns (a private file, never in
    this repository) is left out and reported by name only; so is a section the hold-back screen of
    import_agent_memory.py catches. Like that screen, this is a list of patterns, not a guarantee.
  * A section named in the screen's `skip_sections` is left alone (for one kept by hand at a coarser level).
  * GUARD: an inventory that lists fewer than half the projects relay knows is refused as a bad read.

Usage:
  python3 tools/sync_chatgpt.py --inventory inv.json --config config.json --state state.json --screen screen.json
                                [--apply --host user@host]
The default prints the plan and changes nothing.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import shlex
import shutil
import subprocess
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from import_agent_memory import screen as holdback  # noqa: E402
from relay import engine  # noqa: E402
from relay.textindex import contains, is_cjk  # noqa: E402

PROJECT_TEMPLATE = {"home": "chatgpt", "default_executor": "claude", "kind_executors": {"change": "chatgpt"},
                    "excluded_executors": ["claude-write"], "max_auto_tier": "R1"}
BODY_CAP = 1500
MONEY = re.compile(r"(\$\s?\d|\d[\d,.]*\s?(?:万|千)?\s?(?:美元|美金|刀|元|USD|usd|k\b|K\b|M\b))")
SENTENCE = re.compile(r"[^。！？；.!?;\n]+[。！？；.!?;]?")


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf8")).hexdigest()[:16]


def drop_money(text: str) -> tuple:
    """(text without the sentences that state an amount, how many were dropped)."""
    kept, dropped = [], 0
    for s in SENTENCE.findall(text):
        if MONEY.search(s):
            dropped += 1
        else:
            kept.append(s.strip())
    joined = "".join(k if is_cjk(k[-1:] or "a") or k.endswith(("。", "；", "！", "？")) else k + " " for k in kept)
    return joined.strip(), dropped


def is_work(texts, patterns) -> bool:
    return any(re.search(p, t or "", re.I) for p in patterns for t in texts)


def new_id(name: str, taken: set) -> str:
    ascii_part = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    base = "gpt-" + ascii_part[:30] if len(ascii_part) >= 3 else "gpt-p" + _hash(name)[:6]
    pid, n = base, 2
    while pid in taken:
        pid, n = "%s-%d" % (base, n), n + 1
    return pid


def alias_for(name: str, config: dict) -> list:
    """The name itself as the alias, unless it is too short to be distinctive or it overlaps another project."""
    cjk = any(is_cjk(c) for c in name)
    if (cjk and len(name.strip()) < 2) or (not cjk and len(name.strip()) < 4):
        return []
    for pid, meta in config["projects"].items():
        for word in [pid] + list(meta.get("aliases", [])):
            if contains(name, word) or contains(word, name):
                return []
    return [name]


def plan(inventory: dict, config: dict, state: dict, screen: dict) -> dict:
    patterns = screen.get("work_patterns", [])
    skip = set(screen.get("skip_projects", []))
    known = state.get("projects", {})
    names = [n.strip() for n in inventory.get("projects", []) if n and n.strip()]
    out = {"read_at": inventory.get("read_at"), "add_projects": [], "skipped_projects": [], "missing_projects": [],
           "add_facts": [], "retire_facts": [], "skipped_sections": [], "refused": None}
    if known and len(set(names) & set(known)) < len(known) / 2:
        out["refused"] = "the inventory lists %d of the %d known projects; treating it as a bad read" % (
            len(set(names) & set(known)), len(known))
        return out
    taken = set(config["projects"])
    trial = json.loads(json.dumps(config))
    for name in names:
        if name in known:
            continue
        if name in skip or is_work([name], patterns):
            out["skipped_projects"].append(name)
            continue
        pid = new_id(name, taken)
        taken.add(pid)
        meta = dict(PROJECT_TEMPLATE, title="%s（ChatGPT 项目）" % name, aliases=alias_for(name, trial))
        trial["projects"][pid] = meta
        out["add_projects"].append({"name": name, "id": pid, "project": meta})
    out["missing_projects"] = sorted(n for n in known if n not in names)
    scopes = screen.get("section_scopes", {})
    held = state.get("sections", {})
    for sec in inventory.get("memory_sections", []):
        title, text = (sec.get("title") or "").strip(), (sec.get("text") or "").strip()
        if not title or not text:
            continue
        if title in screen.get("skip_sections", []):
            out["skipped_sections"].append({"title": title, "why": "owner kept it out"})
            continue
        if is_work([title, text], patterns):
            out["skipped_sections"].append({"title": title, "why": "work"})
            continue
        caught = holdback(title, text)
        if caught:
            out["skipped_sections"].append({"title": title, "why": "holdback:" + ",".join(caught)})
            continue
        h = _hash(text)
        prev = held.get(title)
        if prev and prev.get("hash") == h:
            continue
        body, dropped = drop_money(text)
        if not body:
            out["skipped_sections"].append({"title": title, "why": "nothing left without amounts"})
            continue
        if dropped:
            body += "（有 %d 句含金额，未存入 relay。）" % dropped
        out["add_facts"].append({"section": title, "hash": h, "scope": scopes.get(title, "global"),
                                 "title": "%s（ChatGPT 记忆摘要）" % title, "body": body[:BODY_CAP]})
        if prev and prev.get("id"):
            out["retire_facts"].append({"section": title, "id": prev["id"]})
    return out


# ---------------------------------------------------------------- applying

def _ssh(host: str, command: str) -> dict:
    r = subprocess.run(["ssh", host, command], capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError("on %s: %s failed: %s" % (host, command.split()[0], (r.stderr or r.stdout)[-300:]))
    return json.loads(r.stdout) if r.stdout.strip().startswith("{") else {}


def apply(p: dict, config_path: str, state_path: str, host: str, inventory: dict) -> dict:
    state = json.loads(pathlib.Path(state_path).read_text(encoding="utf8")) if pathlib.Path(state_path).exists() else {}
    state.setdefault("projects", {})
    state.setdefault("sections", {})
    done = {"projects_added": [], "facts_added": [], "facts_retired": []}
    if p["add_projects"]:
        cfg = json.loads(pathlib.Path(config_path).read_text(encoding="utf8"))
        for a in p["add_projects"]:
            cfg["projects"][a["id"]] = a["project"]
            if a["id"] not in cfg["principals"]["muse"]["projects"]:
                cfg["principals"]["muse"]["projects"].append(a["id"])
        problems = engine.validate(cfg)
        if problems:
            raise RuntimeError("the new config does not validate: " + "; ".join(problems))
        stamp = time.strftime("%Y%m%d-%H%M%S")
        shutil.copy(config_path, config_path + ".bak-sync-" + stamp)
        pathlib.Path(config_path).write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf8")
        _ssh(host, "cp ~/relay/app/config.json ~/relay/app/config.json.bak-sync-%s" % stamp)
        r = subprocess.run(["scp", "-q", config_path, host + ":relay/app/config.json"], capture_output=True, text=True)
        try:
            if r.returncode != 0:
                raise RuntimeError("copy failed: " + r.stderr[-200:])
            _ssh(host, "chmod 600 ~/relay/app/config.json && ~/bin/relay projects >/dev/null")
        except Exception:
            _ssh(host, "cp ~/relay/app/config.json.bak-sync-%s ~/relay/app/config.json" % stamp)
            raise
        for a in p["add_projects"]:
            state["projects"][a["name"]] = a["id"]
            done["projects_added"].append(a["id"])
    source = "chatgpt:memory-summary %s (read with the owner's consent; work sections and amounts left out)" % (
        inventory.get("read_at") or "")
    for f in p["add_facts"]:
        res = _ssh(host, "~/bin/relay mem-add --type fact --scope %s --title %s --body %s --source %s" % tuple(
            shlex.quote(x) for x in (f["scope"], f["title"], f["body"], source)))
        _ssh(host, "~/bin/relay mem-confirm %s" % shlex.quote(res["id"]))
        state["sections"][f["section"]] = {"id": res["id"], "hash": f["hash"]}
        done["facts_added"].append(res["id"])
    for r_ in p["retire_facts"]:
        _ssh(host, "~/bin/relay mem-retire %s" % shlex.quote(r_["id"]))
        done["facts_retired"].append(r_["id"])
    state["last_sync"] = inventory.get("read_at")
    pathlib.Path(state_path).write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf8")
    return done


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--inventory", required=True)
    ap.add_argument("--config", required=True)
    ap.add_argument("--state", required=True)
    ap.add_argument("--screen", required=True)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--host")
    a = ap.parse_args(argv)
    load = lambda f: json.loads(pathlib.Path(f).read_text(encoding="utf8"))  # noqa: E731
    inventory, config, screen = load(a.inventory), load(a.config), load(a.screen)
    state = load(a.state) if pathlib.Path(a.state).exists() else {}
    p = plan(inventory, config, state, screen)
    report = {"plan": {k: (v if k != "add_projects" else [{"name": x["name"], "id": x["id"],
                                                           "aliases": x["project"]["aliases"]} for x in v])
                       for k, v in p.items()}}
    if a.apply and not p["refused"]:
        if not a.host:
            ap.error("--apply needs --host")
        report["applied"] = apply(p, a.config, a.state, a.host, inventory)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if p["refused"] else 0


if __name__ == "__main__":
    sys.exit(main())
