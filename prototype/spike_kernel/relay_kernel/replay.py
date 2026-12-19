"""I10: the event log alone must be enough to reconstruct every task.

`rebuild_from_events` never reads the `tasks` table. It folds events in `seq` order and also
re-validates each transition against the same TRANSITIONS table the kernel writes with, so a
forged or out-of-order log is refused rather than replayed.
"""
from __future__ import annotations

import json

from .model import TRANSITIONS, ReplayError, task_view


def rebuild_from_events(db) -> dict[str, dict]:
    """Return {task_id: task dict} computed from `events` only."""
    tasks: dict[str, dict] = {}
    for seq, type_, tid, payload in db.execute("SELECT seq, type, task_id, payload FROM events ORDER BY seq"):
        p = json.loads(payload)
        if type_ == "task.created":
            if tid in tasks:
                raise ReplayError(f"event {seq}: task {tid} created twice")
            tasks[tid] = {
                "id": tid, "project": p["project"], "goal": p["goal"], "criteria": p["criteria"],
                "state": "proposed", "reason": None, "priority": p["priority"], "parent_id": p["parent_id"],
                "data_scope": p["data_scope"], "attempt_count": 0, "revision_count": 0, "epoch": 0,
                "artifact_hash": None, "findings": None, "last_fingerprint": None}
            continue
        if type_ not in _REDUCERS:
            continue   # refusals, checks, decisions, budget: no effect on task rows
        if tid not in tasks:
            raise ReplayError(f"event {seq}: {type_} for unknown task {tid}")
        _REDUCERS[type_](tasks[tid], p, seq)
    return tasks


def _transition(t: dict, p: dict, seq: int) -> None:
    if t["state"] != p["from"] or p["to"] not in TRANSITIONS[p["from"]]:
        raise ReplayError(f"event {seq}: illegal transition {p['from']} -> {p['to']} (task is {t['state']})")
    t["state"], t["reason"] = p["to"], p["reason"]


def _leased(t: dict, p: dict, seq: int) -> None:
    if p["epoch"] != t["epoch"] + 1:
        raise ReplayError(f"event {seq}: epoch {p['epoch']} does not follow {t['epoch']}")
    t["epoch"], t["attempt_count"] = p["epoch"], t["attempt_count"] + 1


def _verification_failed(t: dict, p: dict, seq: int) -> None:
    t["findings"], t["last_fingerprint"] = p["findings"], p["fingerprint"]
    t["revision_count"] += p["outcome"] != "fail"


_REDUCERS = {
    "task.transition": _transition,
    "attempt.leased": _leased,
    "attempt.reported": lambda t, p, seq: t.update(artifact_hash=p["artifact_hash"]),
    "verification.failed": _verification_failed,
    "criteria.added": lambda t, p, seq: t.update(criteria=t["criteria"] + p["added"]),
    "criteria.replaced": lambda t, p, seq: t.update(criteria=p["criteria"]),
}


def snapshot_tasks(db) -> dict[str, dict]:
    """The same shape, read from the `tasks` table. Equality with the rebuild is invariant I10."""
    cur = db.execute("SELECT * FROM tasks")
    cols = [c[0] for c in cur.description]
    return {row["id"]: task_view(row) for row in (dict(zip(cols, r)) for r in cur.fetchall())}
