"""The owner's memory vault: one Markdown file per item, plus a derived search index.

The files are the source of truth (readable, diffable, kept in git). The index in SQLite is rebuilt from them.

An item has a `status`. Only `active` items are ever used to steer routing or shown to an executor. Anything an
assistant or an agent writes arrives as `proposed` and stays inert until the owner confirms it.
"""
from __future__ import annotations

import json
import pathlib
import re

from . import store
from .textindex import contains, match_query, segment

TYPES = ("rule", "preference", "decision", "fact")
STATUSES = ("proposed", "active", "retired")
_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,40}$")


def _parse(path: pathlib.Path) -> dict:
    text = path.read_text(encoding="utf8")
    if not text.startswith("---\n"):
        raise ValueError(str(path) + ": missing front matter")
    head, _, body = text[4:].partition("\n---\n")
    meta = {}
    for line in head.splitlines():
        if ":" in line:
            k, _, v = line.partition(":")
            meta[k.strip()] = v.strip()
    item = {
        "id": meta.get("id", path.stem),
        "type": meta.get("type", "fact"),
        "scope": meta.get("scope", "global"),
        "status": meta.get("status", "proposed"),
        "title": meta.get("title", path.stem),
        "keywords": [k.strip() for k in meta.get("keywords", "").split(",") if k.strip()],
        "effect": json.loads(meta["effect"]) if meta.get("effect") else {},
        "source": meta.get("source", "unknown"),
        "body": body.strip(),
        "path": str(path),
    }
    if item["type"] not in TYPES or item["status"] not in STATUSES or not _ID_RE.match(item["id"]):
        raise ValueError(str(path) + ": bad id, type or status")
    return item


def _render(item: dict) -> str:
    head = [
        "id: " + item["id"], "type: " + item["type"], "scope: " + item["scope"], "status: " + item["status"],
        "title: " + item["title"].replace("\n", " "), "keywords: " + ", ".join(item.get("keywords", [])),
        "source: " + item.get("source", "unknown"),
    ]
    if item.get("effect"):
        head.append("effect: " + json.dumps(item["effect"], ensure_ascii=False, sort_keys=True))
    return "---\n" + "\n".join(head) + "\n---\n" + item["body"].strip() + "\n"


def reindex(conn, vault: str) -> dict:
    """Rebuild the index from the files. Returns counts; unreadable files are reported, never guessed at."""
    conn.execute("DELETE FROM mem_items")
    conn.execute("DELETE FROM mem_fts")
    loaded, errors = 0, []
    for path in sorted(pathlib.Path(vault).rglob("*.md")):
        try:
            it = _parse(path)
        except (ValueError, json.JSONDecodeError) as exc:
            errors.append(str(exc))
            continue
        conn.execute(
            "INSERT OR REPLACE INTO mem_items VALUES (?,?,?,?,?,?,?,?,?,?)",
            (it["id"], it["type"], it["scope"], it["status"], it["title"], it["body"],
             json.dumps(it["keywords"], ensure_ascii=False), json.dumps(it["effect"], ensure_ascii=False),
             it["source"], it["path"]),
        )
        conn.execute("INSERT INTO mem_fts(id, seg) VALUES (?,?)",
                     (it["id"], segment(" ".join([it["title"], it["body"], " ".join(it["keywords"])]))))
        loaded += 1
    return {"loaded": loaded, "errors": errors}


def _scopes(project) -> list:
    return ["global"] + (["project:" + project] if project else [])


def _row(r) -> dict:
    d = dict(r)
    d["keywords"] = json.loads(d["keywords"])
    d["effect"] = json.loads(d["effect"])
    return d


def search(conn, query: str, project=None, k: int = 5, include_proposed: bool = False) -> list:
    """Lexical search limited to the global scope and the given project. Other projects never leak in."""
    q = match_query(query)
    if not q:
        return []
    scopes = _scopes(project)
    statuses = ["active", "proposed"] if include_proposed else ["active"]
    sql = (
        "SELECT i.* FROM mem_fts f JOIN mem_items i ON i.id = f.id WHERE mem_fts MATCH ? "
        "AND i.scope IN (%s) AND i.status IN (%s) ORDER BY bm25(mem_fts) LIMIT ?"
        % (",".join("?" * len(scopes)), ",".join("?" * len(statuses)))
    )
    return [_row(r) for r in conn.execute(sql, [q] + scopes + statuses + [k])]


def rules_for(conn, text: str, project=None) -> list:
    """Active rules and preferences in scope whose keywords appear in the text (no keywords = always applies).

    Project-scoped items come after global ones, so a project rule overrides a global one on the same effect key.
    """
    scopes = _scopes(project)
    sql = ("SELECT * FROM mem_items WHERE status='active' AND type IN ('rule','preference') AND scope IN (%s) "
           "ORDER BY CASE scope WHEN 'global' THEN 0 ELSE 1 END, id" % ",".join("?" * len(scopes)))
    out = []
    for r in conn.execute(sql, scopes):
        it = _row(r)
        if not it["keywords"] or any(contains(text, kw) for kw in it["keywords"]):
            out.append(it)
    return out


def routed_projects(conn, text: str) -> list:
    """Project ids that the owner's confirmed global rules attach to words in this text.

    Only rules with keywords count: a rule that names a project but no words would route everything.
    """
    out = []
    for r in conn.execute("SELECT * FROM mem_items WHERE status='active' AND type='rule' AND scope='global' ORDER BY id"):
        it = _row(r)
        pid = it["effect"].get("project")
        if pid and pid not in out and any(contains(text, kw) for kw in it["keywords"]):
            out.append(pid)
    return out


def proposed_since(conn, actor: str, since: float) -> int:
    return conn.execute("SELECT COUNT(*) c FROM events WHERE kind='memory_proposed' AND actor=? AND ts>?",
                        (actor, since)).fetchone()["c"]


def propose(conn, vault: str, type_: str, scope: str, title: str, body: str, source: str,
            keywords=(), effect=None, actor: str = "system", status: str = "proposed") -> str:
    """Write a new item. Default `proposed`: no effect on anything until the owner confirms it.

    `active` on creation is accepted only for a plain record (decision or fact) — never for an item that steers.
    """
    if type_ not in TYPES:
        raise ValueError("unknown memory type")
    if status != "proposed" and (status != "active" or type_ in ("rule", "preference") or effect):
        raise ValueError("an item that steers behaviour must start as proposed")
    mid = store.new_id(type_[0])
    folder = pathlib.Path(vault) / scope.replace(":", "-")
    folder.mkdir(parents=True, exist_ok=True)
    item = {"id": mid, "type": type_, "scope": scope, "status": status, "title": title, "body": body,
            "keywords": list(keywords), "effect": effect or {}, "source": source}
    (folder / (mid + ".md")).write_text(_render(item), encoding="utf8")
    store.event(conn, None, "memory_proposed", actor, id=mid, type=type_, scope=scope, source=source)
    reindex(conn, vault)
    return mid


def set_status(conn, vault: str, mem_id: str, status: str, actor: str, keywords=None, effect=None,
               relayed_by=None, owner_words=None) -> dict:
    """Owner-only by construction: the Muse gate does not expose it and the CLI refuses other principals.

    The owner may set the item's keywords and effect in the same step, which is how something an assistant
    passed on (always without either) becomes a rule that steers.
    """
    if actor != "owner":
        raise PermissionError("only the owner changes a memory item's status")
    if status not in STATUSES:
        raise ValueError("unknown status")
    row = conn.execute("SELECT path FROM mem_items WHERE id=?", (mem_id,)).fetchone()
    if not row:
        raise KeyError(mem_id)
    path = pathlib.Path(row["path"])
    item = _parse(path)
    old = item["status"]
    item["status"] = status
    if keywords is not None:
        item["keywords"] = list(keywords)
    if effect is not None:
        item["effect"] = dict(effect)
    path.write_text(_render(item), encoding="utf8")
    extra = {"relayed_by": relayed_by, "owner_words": owner_words} if relayed_by else {}
    store.event(conn, None, "memory_status", actor, id=mem_id, **{"from": old, "to": status}, **extra)
    reindex(conn, vault)
    return {"id": mem_id, "from": old, "to": status}
