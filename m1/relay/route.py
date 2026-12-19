"""Deterministic project routing. No model is involved; a model may only add a *tentative* suggestion later.

Rules (settled by the M0 triage tests):
- a distinctive project id in the text wins;
- an id that is also an everyday word (listed among its own aliases) counts only as an alias;
- two projects named -> ambiguous, never pick one silently;
- any mention of a project the submitting principal may not see -> no route at all.
"""
from __future__ import annotations

from .textindex import contains, norm


def _matches(text: str, projects: dict):
    by_id, by_alias = set(), set()
    for pid, meta in projects.items():
        if contains(text, pid):
            by_id.add(pid)
        if any(contains(text, a) for a in meta.get("aliases", [])):
            by_alias.add(pid)
    return by_id, by_alias


def route(text: str, visible: dict, hidden: dict) -> dict:
    v_id, v_alias = _matches(text, visible)
    h_id, h_alias = _matches(text, hidden)
    restricted = sorted(h_id | h_alias)
    strong = {p for p in v_id if norm(p) not in {norm(a) for a in visible[p].get("aliases", [])}}
    weak = (v_id - strong) | v_alias
    if len(strong) == 1:
        result = {"project": next(iter(strong)), "basis": "explicit_id"}
    elif len(strong) > 1 or len(weak) > 1:
        result = {"project": None, "basis": "ambiguous", "candidates": sorted(strong | weak)}
    elif len(weak) == 1:
        pid = next(iter(weak))
        result = {"project": pid, "basis": "explicit_id" if pid in v_id else "alias"}
    else:
        result = {"project": None, "basis": "none"}
    if restricted:
        result = {"project": None, "basis": "restricted"}
    result["restricted_attempt"] = bool(restricted)
    return result
