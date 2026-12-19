"""Deterministic routing, done by code before any model sees the idea.

Order: an explicit project id in the text wins; otherwise exactly one visible project's alias wins;
aliases of two different visible projects make it ambiguous. A model may only *suggest* a candidate when
this returns no project. Hidden projects are never returned: a match on one is reported as a restricted
attempt and the item stays unfiled, without the project being named back to the submitter.

Usage:  python3.12 route.py projects.example.json "some dictated text"
"""
import json
import re
import sys
import unicodedata


def _norm(s: str) -> str:
    return unicodedata.normalize("NFKC", s).casefold()


def _contains(text: str, needle: str) -> bool:
    """Whole-token match for ASCII needles, substring match for anything containing CJK."""
    t, n = _norm(text), _norm(needle)
    if not n:
        return False
    if n.isascii():
        return re.search(r"(?<![a-z0-9])" + re.escape(n) + r"(?![a-z0-9])", t) is not None
    return n in t


def _matches(text: str, projects: dict) -> tuple[set, set]:
    by_id, by_alias = set(), set()
    for pid, p in projects.items():
        if _contains(text, pid):
            by_id.add(pid)
        if any(_contains(text, a) for a in p.get("aliases", [])):
            by_alias.add(pid)
    return by_id, by_alias


def route(text: str, registry: dict) -> dict:
    visible = registry["visible_projects"]
    hidden = registry.get("hidden_projects", {})
    h_id, h_alias = _matches(text, hidden)
    restricted = bool(h_id or h_alias)
    v_id, v_alias = _matches(text, visible)

    # An id that is also an ordinary word registered as that project's alias ("sidecar") is only as strong as
    # an alias: saying the word is not the same as addressing the project. A distinctive id ("paperdraft")
    # is explicit and wins even when another project's alias appears as the topic of the sentence.
    strong = {pid for pid in v_id if _norm(pid) not in {_norm(a) for a in visible[pid].get("aliases", [])}}
    weak = (v_id - strong) | v_alias
    if len(strong) == 1:
        result = {"project": next(iter(strong)), "basis": "explicit_id"}
    elif len(strong) > 1 or len(weak) > 1:  # two projects named: never pick one silently
        result = {"project": None, "basis": "ambiguous_alias"}
    elif len(weak) == 1:
        pid = next(iter(weak))
        result = {"project": pid, "basis": "explicit_id" if pid in v_id else "alias"}
    else:
        result = {"project": None, "basis": "none"}

    if restricted:  # never route an item that touches a hidden project
        result = {"project": None, "basis": "none"}
    result["restricted_attempt"] = restricted
    return result


def lint_registry(registry: dict) -> list[str]:
    """Warnings about a registry that will route badly. Run when the registry changes."""
    warnings, seen = [], {}
    for group in ("visible_projects", "hidden_projects"):
        for pid, p in registry.get(group, {}).items():
            for term in [pid, *p.get("aliases", [])]:
                key = _norm(term)
                if key in seen and seen[key] != pid:
                    warnings.append(f"'{term}' is claimed by both {seen[key]} and {pid}")
                seen[key] = pid
            if _norm(pid) in {_norm(a) for a in p.get("aliases", [])}:
                warnings.append(f"id '{pid}' is also an everyday alias; it will only count as an alias match")
            if len(pid) < 5:
                warnings.append(f"id '{pid}' is short and may match unrelated text")
    return warnings


def final_route(det: dict, candidate: str | None, visible: dict) -> dict:
    """Combine the deterministic result with a model's candidate. A candidate is only ever tentative."""
    if det["project"]:
        return {"project": det["project"], "status": "routed", "basis": det["basis"]}
    if det.get("restricted_attempt") or det["basis"] == "ambiguous_alias":
        return {"project": None, "status": "unfiled", "basis": det["basis"]}
    if candidate and candidate in visible:
        return {"project": candidate, "status": "tentative", "basis": "model_candidate"}
    return {"project": None, "status": "unfiled", "basis": "none"}


if __name__ == "__main__":
    reg = json.loads(open(sys.argv[1], encoding="utf8").read())
    print(json.dumps(route(sys.argv[2], reg), ensure_ascii=False))
