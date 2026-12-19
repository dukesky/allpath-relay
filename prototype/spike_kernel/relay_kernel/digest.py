"""The owner digest: what is proven done, what needs the owner, and what is simply not done.

A task appears under "verified with evidence" only together with the passing checks for its
current artifact (I1); everything else is listed as not done, with its state and reason.
"""
from __future__ import annotations

import json
from typing import Optional

from .model import task_view


def build_digest(db, project: Optional[str] = None) -> dict:
    """Pure read. Contains no timestamps, so identical situations produce identical digests."""
    rows = db.execute("SELECT * FROM tasks WHERE (?1 IS NULL OR project = ?1) ORDER BY seq", (project,)).fetchall()
    tasks = [task_view(r) for r in rows]
    ids = {t["id"] for t in tasks}

    verified = []
    for t in (t for t in tasks if t["state"] == "verified"):
        checks = db.execute(
            "SELECT kind, actor, verdict, evidence_ref FROM checks WHERE task_id=? AND artifact_hash=? "
            "AND verdict='pass' ORDER BY id", (t["id"], t["artifact_hash"])).fetchall()
        verified.append({"task_id": t["id"], "goal": t["goal"], "artifact_hash": t["artifact_hash"],
                         "evidence": [dict(c) for c in checks]})

    waiting = []
    for d in db.execute("SELECT * FROM decisions WHERE status='pending' ORDER BY id").fetchall():
        blocks = [r[0] for r in db.execute(
            "SELECT b.task_id FROM decision_blocks b JOIN tasks t ON t.id=b.task_id "
            "WHERE b.decision_id=? ORDER BY t.seq", (d["id"],))]
        if ids.intersection(blocks):
            waiting.append({"kind": "decision", "decision_id": d["id"], "question": d["question"],
                            "options": json.loads(d["options"]), "recommendation": d["recommendation"],
                            "default_action": d["default_action"], "deadline": d["deadline"], "blocks": blocks})
    waiting += [{"kind": "approval", "task_id": t["id"], "goal": t["goal"], "proposed_under": t["parent_id"]}
                for t in tasks if t["state"] == "proposed"]

    not_done = [{"task_id": t["id"], "goal": t["goal"], "state": t["state"], "reason": t["reason"]}
                for t in tasks if t["state"] != "verified"]
    return {"project": project, "verified_with_evidence": verified, "waiting_on_you": waiting, "not_done": not_done}


def render_digest(d: dict) -> str:
    out = [f"DIGEST for project: {d['project'] or '(all)'}", ""]
    out.append(f"VERIFIED WITH EVIDENCE ({len(d['verified_with_evidence'])})")
    for v in d["verified_with_evidence"]:
        out.append(f"  [{v['task_id']}] {v['goal']}")
        out.append(f"        artifact sha256:{v['artifact_hash'][:16]}")
        for e in v["evidence"]:
            out.append(f"        {e['kind']:<13} {e['verdict']} by {e['actor']}: {e['evidence_ref']}")
    out += ["", f"WAITING ON YOU ({len(d['waiting_on_you'])})"]
    for w in d["waiting_on_you"]:
        if w["kind"] == "decision":
            out.append(f"  decision #{w['decision_id']}: {w['question']}")
            out.append(f"        options: {', '.join(f'{k} ({v})' for k, v in w['options'].items())}")
            out.append(f"        recommended: {w['recommendation']}   if unanswered: {w['default_action']}")
            out.append(f"        blocks: {', '.join(w['blocks'])}")
        else:
            out.append(f"  approve or drop proposed task [{w['task_id']}] {w['goal']}")
    out += ["", f"NOT DONE ({len(d['not_done'])})"]
    for n in d["not_done"]:
        out.append(f"  [{n['task_id']}] {n['goal']}")
        out.append(f"        state: {n['state']}" + (f" ({n['reason']})" if n["reason"] else ""))
    return "\n".join(out)
