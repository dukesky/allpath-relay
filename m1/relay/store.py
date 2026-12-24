"""SQLite ledger: one writer, WAL, and an append-only hash-chained event log.

Every state change goes through `event()`, so the task table can be checked against the log (`verify_chain`).
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
import uuid

SCHEMA = """
CREATE TABLE IF NOT EXISTS submissions (
  id TEXT PRIMARY KEY, principal TEXT NOT NULL, external_id TEXT, text TEXT NOT NULL,
  project_hint TEXT, created_at REAL NOT NULL, UNIQUE(principal, external_id));
CREATE TABLE IF NOT EXISTS tasks (
  id TEXT PRIMARY KEY, submission_id TEXT NOT NULL, principal TEXT NOT NULL, text TEXT NOT NULL,
  project TEXT, basis TEXT, executor TEXT, tier TEXT, state TEXT NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 0, lease_id TEXT, lease_until REAL, session_ref TEXT,
  result_label TEXT, result_summary TEXT, rules_applied TEXT NOT NULL DEFAULT '[]',
  created_at REAL NOT NULL, updated_at REAL NOT NULL, kind TEXT, redo_of TEXT, verdict TEXT);
CREATE TABLE IF NOT EXISTS events (
  seq INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, task_id TEXT, kind TEXT NOT NULL,
  actor TEXT NOT NULL, data TEXT NOT NULL, prev_hash TEXT NOT NULL, hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS questions (
  id TEXT PRIMARY KEY, task_id TEXT NOT NULL, kind TEXT NOT NULL, text TEXT NOT NULL, options TEXT NOT NULL,
  state TEXT NOT NULL DEFAULT 'open', answer TEXT, answered_by TEXT, created_at REAL NOT NULL, answered_at REAL,
  detail TEXT, words TEXT);
CREATE TABLE IF NOT EXISTS messages (
  id TEXT PRIMARY KEY, audience TEXT NOT NULL, task_id TEXT, kind TEXT NOT NULL, body TEXT NOT NULL,
  created_at REAL NOT NULL, acked_at REAL);
CREATE TABLE IF NOT EXISTS sessions (
  project TEXT NOT NULL, executor TEXT NOT NULL, session_ref TEXT NOT NULL, updated_at REAL NOT NULL,
  PRIMARY KEY(project, executor));
CREATE TABLE IF NOT EXISTS flags (name TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS mem_items (
  id TEXT PRIMARY KEY, type TEXT NOT NULL, scope TEXT NOT NULL, status TEXT NOT NULL, title TEXT NOT NULL,
  body TEXT NOT NULL, keywords TEXT NOT NULL, effect TEXT NOT NULL, source TEXT NOT NULL, path TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS notes (
  id TEXT PRIMARY KEY, principal TEXT NOT NULL, project TEXT NOT NULL, source TEXT NOT NULL, session TEXT,
  text TEXT NOT NULL, created_at REAL NOT NULL, updated_at REAL NOT NULL, UNIQUE(source, session));
CREATE TABLE IF NOT EXISTS cards (
  project TEXT PRIMARY KEY, source TEXT NOT NULL, body TEXT NOT NULL, updated_at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS notes_by_time ON notes(updated_at);
CREATE VIRTUAL TABLE IF NOT EXISTS mem_fts USING fts5(id UNINDEXED, seg);
"""

# Columns added after a ledger may already exist: CREATE TABLE IF NOT EXISTS leaves an old table as it is, so
# connect() adds each missing one in place. Only nullable columns with no default, so old rows stay as they were.
ADDED_COLUMNS = (("tasks", "kind", "TEXT"), ("tasks", "redo_of", "TEXT"), ("tasks", "verdict", "TEXT"),
                 ("questions", "detail", "TEXT"), ("questions", "words", "TEXT"))

GENESIS = "0" * 64


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, timeout=10, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=10000")
    conn.executescript(SCHEMA)
    migrate(conn)
    return conn


def migrate(conn) -> list:
    """Adds the columns of ADDED_COLUMNS that a ledger made by an older version lacks. Safe to run on every start
    and from two processes at once. Returns what it added."""
    added = []
    for table, column, decl in ADDED_COLUMNS:
        have = {r["name"] for r in conn.execute("PRAGMA table_info(%s)" % table)}
        if not have or column in have:  # no such table here, or nothing to add
            continue
        try:
            conn.execute("ALTER TABLE %s ADD COLUMN %s %s" % (table, column, decl))
            added.append(table + "." + column)
        except sqlite3.OperationalError as exc:
            if "duplicate column" not in str(exc).lower():  # another process added it first
                raise
    return added


def new_id(prefix: str) -> str:
    return prefix + "-" + uuid.uuid4().hex[:8]


def now() -> float:
    return time.time()


def _digest(prev: str, ts: float, task_id, kind: str, actor: str, data_json: str) -> str:
    payload = json.dumps([prev, repr(ts), task_id, kind, actor, data_json], ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf8")).hexdigest()


def event(conn, task_id, kind: str, actor: str, **data) -> None:
    row = conn.execute("SELECT hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
    prev = row["hash"] if row else GENESIS
    ts = now()
    data_json = json.dumps(data, ensure_ascii=False, sort_keys=True)
    conn.execute(
        "INSERT INTO events(ts, task_id, kind, actor, data, prev_hash, hash) VALUES (?,?,?,?,?,?,?)",
        (ts, task_id, kind, actor, data_json, prev, _digest(prev, ts, task_id, kind, actor, data_json)),
    )


def verify_chain(conn) -> tuple:
    """Returns (ok, number_of_events, first_bad_seq_or_None)."""
    prev, count = GENESIS, 0
    for r in conn.execute("SELECT * FROM events ORDER BY seq"):
        count += 1
        if r["prev_hash"] != prev or r["hash"] != _digest(prev, r["ts"], r["task_id"], r["kind"], r["actor"], r["data"]):
            return False, count, r["seq"]
        prev = r["hash"]
    return True, count, None


def set_state(conn, task_id: str, state: str, actor: str, note=None, **fields) -> None:
    """The only way a task changes state. `fields` are task columns; `note` is recorded in the event only."""
    old = conn.execute("SELECT state FROM tasks WHERE id=?", (task_id,)).fetchone()["state"]
    cols = dict(fields, state=state, updated_at=now())
    sets = ", ".join(k + "=?" for k in cols)
    conn.execute("UPDATE tasks SET " + sets + " WHERE id=?", list(cols.values()) + [task_id])
    logged = {k: v for k, v in fields.items() if k != "result_summary"}  # executor text stays out of the log
    logged.update(note or {})
    event(conn, task_id, "state", actor, **dict(logged, **{"from": old, "to": state}))


def message(conn, audience: str, task_id, kind: str, **body) -> str:
    mid = new_id("m")
    conn.execute(
        "INSERT INTO messages(id, audience, task_id, kind, body, created_at) VALUES (?,?,?,?,?,?)",
        (mid, audience, task_id, kind, json.dumps(body, ensure_ascii=False), now()),
    )
    return mid


def flag(conn, name: str, value=None):
    if value is None:
        row = conn.execute("SELECT value FROM flags WHERE name=?", (name,)).fetchone()
        return row["value"] if row else None
    conn.execute("INSERT INTO flags(name, value) VALUES (?,?) ON CONFLICT(name) DO UPDATE SET value=excluded.value",
                 (name, str(value)))
    return str(value)
