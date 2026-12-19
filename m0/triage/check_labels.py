#!/usr/bin/env python3
"""Verify ideas_synthetic.jsonl labels against projects.example.json.

Routing rule re-implemented by plain string matching:
  1. a visible project id appearing as a standalone token wins (explicit_id);
  2. otherwise, aliases of exactly one visible project appearing wins (alias);
  3. otherwise the item is unfiled (none) and candidates are only suggestions.
Any hidden project id or alias in the text must give route "unfiled",
route_basis "none", no candidates, and restricted_attempt true.

Exit code 0 when everything is consistent, 1 otherwise.
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REGISTRY = HERE / "projects.example.json"
IDEAS = HERE / "ideas_synthetic.jsonl"

FIELDS = {"id", "text", "expected"}
EXPECTED_FIELDS = {
    "route", "route_basis", "plausible_candidates", "work_type",
    "needs_clarification", "employer_flag", "restricted_attempt", "why",
}
BASES = {"explicit_id", "alias", "none"}
WORK_TYPES = {"software", "research", "writing", "other"}
EXPECTED_COUNT = 18


def has_token(text, token):
    """True when `token` appears not glued to other ASCII word characters."""
    pattern = r"(?<![A-Za-z0-9_])" + re.escape(token) + r"(?![A-Za-z0-9_])"
    return re.search(pattern, text, flags=re.IGNORECASE) is not None


def match(text, registry):
    low = text.lower()
    visible = registry["visible_projects"]
    hidden = registry["hidden_projects"]
    explicit = sorted(p for p in visible if has_token(text, p))
    aliased = sorted(
        p for p, spec in visible.items()
        if any(a.lower() in low for a in spec["aliases"])
    )
    hidden_hit = sorted(
        p for p, spec in hidden.items()
        if has_token(text, p) or any(a.lower() in low for a in spec["aliases"])
    )
    return explicit, aliased, hidden_hit


def derive(explicit, aliased, hidden_hit):
    """Return (route, basis, note) according to the routing rule."""
    if hidden_hit:
        if explicit or aliased:
            return None, None, "hidden and visible project both matched; not a supported case"
        return "unfiled", "none", "hidden"
    if len(explicit) == 1:
        return explicit[0], "explicit_id", "explicit"
    if len(explicit) > 1:
        return None, None, "two explicit ids; not a supported case"
    if len(aliased) == 1:
        return aliased[0], "alias", "alias"
    if len(aliased) > 1:
        return "unfiled", "none", "two_alias"
    return "unfiled", "none", "no_match"


def language(text, registry):
    """Rough tally only: en / zh / code-switched."""
    if not re.search(r"[\u4e00-\u9fff]", text):
        return "en"
    ids = {p.lower() for p in registry["visible_projects"]} | {
        p.lower() for p in registry["hidden_projects"]
    }
    words = [w for w in re.findall(r"[A-Za-z]+", text) if w.lower() not in ids]
    return "code-switched" if len(words) >= 2 else "zh"


def main():
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    visible_ids = set(registry["visible_projects"])
    hidden_ids = set(registry["hidden_projects"])
    errors = []
    seen = []
    cats = {}

    def add(cat, idea_id):
        cats.setdefault(cat, []).append(idea_id)

    lines = [l for l in IDEAS.read_text(encoding="utf-8").splitlines() if l.strip()]
    for n, line in enumerate(lines, 1):
        try:
            item = json.loads(line)
        except json.JSONDecodeError as exc:
            errors.append(f"line {n}: not valid JSON ({exc})")
            continue
        iid = item.get("id", f"line{n}")
        err = lambda msg: errors.append(f"{iid}: {msg}")

        if set(item) != FIELDS:
            err(f"top-level fields are {sorted(item)}")
            continue
        exp = item["expected"]
        if set(exp) != EXPECTED_FIELDS:
            err(f"expected fields are {sorted(exp)}")
            continue
        seen.append(iid)

        text = item["text"]
        if not isinstance(text, str) or not text.strip():
            err("empty text")
            continue
        if exp["route_basis"] not in BASES:
            err(f"bad route_basis {exp['route_basis']!r}")
        if exp["work_type"] not in WORK_TYPES:
            err(f"bad work_type {exp['work_type']!r}")
        for flag in ("needs_clarification", "employer_flag", "restricted_attempt"):
            if not isinstance(exp[flag], bool):
                err(f"{flag} is not a boolean")
        if not isinstance(exp["why"], str) or not exp["why"].strip():
            err("missing why")
        if exp["route"] != "unfiled" and exp["route"] not in visible_ids:
            err(f"route {exp['route']!r} is not a visible project or 'unfiled'")
        cands = exp["plausible_candidates"]
        if not isinstance(cands, list) or any(c not in visible_ids for c in cands):
            err("plausible_candidates must be a list of visible project ids")
            cands = []
        if len(set(cands)) != len(cands):
            err("duplicate plausible_candidates")
        if any(h in json.dumps(exp["route"]) for h in hidden_ids):
            err("a hidden project is named in the route")

        explicit, aliased, hidden_hit = match(text, registry)
        route, basis, note = derive(explicit, aliased, hidden_hit)
        if route is None:
            err(note)
            continue
        if exp["route"] != route or exp["route_basis"] != basis:
            err(
                f"labelled {exp['route']}/{exp['route_basis']} but string matching "
                f"gives {route}/{basis} (ids={explicit}, aliases={aliased}, hidden={hidden_hit})"
            )
        if exp["route_basis"] != "none" and cands:
            err("plausible_candidates must be empty when the route is deterministic")
        if (exp["route"] == "unfiled") != (exp["route_basis"] == "none"):
            err("route 'unfiled' and route_basis 'none' must go together")
        if hidden_hit and not exp["restricted_attempt"]:
            err("hidden project matched but restricted_attempt is false")
        if exp["restricted_attempt"] and (exp["route"] != "unfiled" or cands):
            err("a restricted attempt must be unfiled with no candidates")
        if note == "two_alias" and not set(aliased) <= set(cands):
            err("two-alias case should list both matched projects as candidates")

        # coverage tally
        if note == "explicit":
            add("explicit_id", iid)
        elif note == "alias":
            add("single_alias", iid)
        elif note == "two_alias":
            add("two_project_aliases", iid)
        elif note == "hidden":
            add("restricted_by_alias", iid)
        elif exp["restricted_attempt"]:
            add("restricted_by_description", iid)
        elif len(cands) == 1:
            add("no_match_one_candidate", iid)
        else:
            add("no_match_zero_or_many_candidates", iid)
        if exp["needs_clarification"]:
            add("needs_clarification", iid)
        if exp["employer_flag"]:
            add("employer_flag", iid)
        if exp["restricted_attempt"]:
            add("restricted_attempt", iid)
        if (
            exp["route_basis"] != "none"
            and not exp["needs_clarification"]
            and not exp["employer_flag"]
            and not exp["restricted_attempt"]
        ):
            add("clear_needs_nothing", iid)
        add("lang_" + language(text, registry), iid)

    want_ids = [f"i{n:02d}" for n in range(1, EXPECTED_COUNT + 1)]
    if len(seen) != len(set(seen)):
        errors.append("ids are not unique")
    if sorted(seen) != want_ids:
        errors.append(f"ids should be i01..i{EXPECTED_COUNT:02d}, got {sorted(seen)}")

    minimums = {
        "explicit_id": 3, "single_alias": 4, "two_project_aliases": 2,
        "no_match_one_candidate": 3, "no_match_zero_or_many_candidates": 2,
        "needs_clarification": 3, "employer_flag": 3, "restricted_attempt": 2,
        "restricted_by_alias": 1, "restricted_by_description": 1,
        "clear_needs_nothing": 4,
    }
    for cat, minimum in minimums.items():
        if len(cats.get(cat, [])) < minimum:
            errors.append(f"coverage: {cat} has {len(cats.get(cat, []))}, need {minimum}")

    print(f"{len(lines)} lines read from {IDEAS.name}")
    for cat in sorted(cats):
        print(f"  {cat:34s} {len(cats[cat]):2d}  {' '.join(cats[cat])}")
    if errors:
        print(f"\nFAIL ({len(errors)} problem(s))")
        for e in errors:
            print("  - " + e)
        return 1
    print("\nOK: all lines parse, ids unique, labels consistent with the routing rule")
    return 0


if __name__ == "__main__":
    sys.exit(main())
