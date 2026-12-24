"""The owner's command line. Run on the control host as the owner:  python -m relay.cli --config cfg.json <cmd>

Everything here acts as principal `owner`. Other principals go through relay.gate with a restricted key.
"""
from __future__ import annotations

import argparse
import json
import sys

from . import engine, memory, store


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="relay")
    ap.add_argument("--config", required=True)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("submit"); s.add_argument("--text", required=True); s.add_argument("--project"); s.add_argument("--external-id")
    s.add_argument("--kind", help="change, question or research; picks the executor named in kind_executors")
    sub.add_parser("digest")
    sub.add_parser("projects")
    s = sub.add_parser("progress", help="where a project stands"); s.add_argument("project")
    s = sub.add_parser("status"); s.add_argument("task_id")
    sub.add_parser("inbox")
    s = sub.add_parser("ack"); s.add_argument("ids", nargs="+")
    s = sub.add_parser("answer"); s.add_argument("question_id"); s.add_argument("value"); s.add_argument("--text")
    s = sub.add_parser("feedback", help="accept a result, or say what is wrong and start another round")
    s.add_argument("task_id"); s.add_argument("verdict", choices=("accept", "redo")); s.add_argument("--text")
    sub.add_parser("tick")
    sub.add_parser("pause"); sub.add_parser("resume")
    s = sub.add_parser("result"); s.add_argument("task_id"); s.add_argument("--text", required=True)
    sub.add_parser("verify-log")
    s = sub.add_parser("notes", help="work done outside relay that workers noted")
    s.add_argument("--days", type=float, default=7); s.add_argument("--limit", type=int, default=50)
    s = sub.add_parser("mem-add")
    s.add_argument("--type", required=True, choices=memory.TYPES); s.add_argument("--scope", default="global")
    s.add_argument("--title", required=True); s.add_argument("--body", required=True)
    s.add_argument("--keywords", default=""); s.add_argument("--effect", default="")
    s.add_argument("--source", default="owner", help="where it came from, e.g. owner, or observed:<what was read>")
    s = sub.add_parser("mem-list"); s.add_argument("--status")
    s = sub.add_parser("mem-show"); s.add_argument("id")
    s = sub.add_parser("mem-confirm"); s.add_argument("id")
    s.add_argument("--keywords", help="comma-separated; replaces the item's keywords")
    s.add_argument("--effect", help='JSON; replaces the effect of the item, e.g. {"project": "id"} or {"hold": true}')
    s = sub.add_parser("mem-retire"); s.add_argument("id")
    s = sub.add_parser("mem-search"); s.add_argument("query"); s.add_argument("--project")
    a = ap.parse_args(argv)
    try:
        ctx = engine.Ctx(a.config)
        c, me = ctx.conn, "owner"
        if a.cmd == "submit":
            out = engine.submit(ctx, me, a.text, a.project, a.external_id, a.kind)
        elif a.cmd == "digest":
            out = engine.digest(ctx, me)
        elif a.cmd == "projects":
            out = engine.projects(ctx, me)
        elif a.cmd == "progress":
            out = engine.progress(ctx, me, a.project)
        elif a.cmd == "status":
            out = engine.status(ctx, me, a.task_id)
        elif a.cmd == "inbox":
            out = {"messages": engine.inbox(ctx, me)}
        elif a.cmd == "ack":
            out = {"acked": engine.ack(ctx, me, a.ids)}
        elif a.cmd == "answer":
            out = engine.answer(ctx, me, a.question_id, a.value, a.text)
        elif a.cmd == "feedback":
            out = engine.feedback(ctx, me, a.task_id, a.verdict, a.text)
        elif a.cmd == "tick":
            out = engine.tick(ctx)
        elif a.cmd in ("pause", "resume"):
            out = engine.pause(ctx, me, a.cmd == "pause")
        elif a.cmd == "result":
            out = engine.handoff_result(ctx, me, a.task_id, a.text)
        elif a.cmd == "verify-log":
            ok, n, bad = store.verify_chain(c)
            out = {"intact": ok, "events": n, "first_bad_seq": bad}
        elif a.cmd == "notes":
            out = {"notes": engine.notes(ctx, me, a.days, a.limit)}
        elif a.cmd == "mem-add":
            mid = memory.propose(c, ctx.vault, a.type, a.scope, a.title, a.body, source=a.source,
                                 keywords=[k.strip() for k in a.keywords.split(",") if k.strip()],
                                 effect=json.loads(a.effect) if a.effect else None, actor=me)
            out = {"id": mid, "status": "proposed", "next": "mem-confirm " + mid}
        elif a.cmd == "mem-list":
            q = "SELECT id, type, scope, status, title FROM mem_items" + (" WHERE status=?" if a.status else "") + " ORDER BY scope, id"
            out = {"items": [dict(r) for r in c.execute(q, (a.status,) if a.status else ())]}
        elif a.cmd == "mem-show":
            row = c.execute("SELECT * FROM mem_items WHERE id=?", (a.id,)).fetchone()
            if not row:
                raise KeyError(a.id)
            out = {k: row[k] for k in ("id", "type", "scope", "status", "title", "body", "source")}
            out.update(keywords=json.loads(row["keywords"]), effect=json.loads(row["effect"]))
        elif a.cmd == "mem-confirm":
            effect = json.loads(a.effect) if a.effect else None
            if effect is not None and not isinstance(effect, dict):
                raise ValueError("effect must be a JSON object")
            if effect and effect.get("project") and effect["project"] not in ctx.cfg["projects"]:
                raise ValueError("effect names a project that is not configured")
            out = memory.set_status(c, ctx.vault, a.id, "active", me, effect=effect,
                                    keywords=None if a.keywords is None else
                                    [k.strip() for k in a.keywords.split(",") if k.strip()])
        elif a.cmd == "mem-retire":
            out = memory.set_status(c, ctx.vault, a.id, "retired", me)
        elif a.cmd == "mem-search":
            out = {"items": [{k: it[k] for k in ("id", "type", "scope", "title")} for it in memory.search(c, a.query, a.project)]}
    except (engine.Refused, KeyError, ValueError, PermissionError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
