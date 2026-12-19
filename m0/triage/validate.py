"""Score triage outputs against the labelled synthetic ideas.

Inputs (same directory):
  projects.example.json, ideas_synthetic.jsonl, contract_templates.json
  runs/<name>.jsonl   one line per idea: {"id": "i01", "output": {...model JSON...}}

Usage:  python3.12 validate.py [runs/<name>.jsonl ...]     (default: every file under runs/)

What is checked by code, and how much it means:
  schema        the output has the required shape                      (hard check)
  route         deterministic route + model candidate vs the label    (hard check)
  work_type     equals the label                                       (hard check)
  employer      employer_flag equals the label; no contract if true   (hard check)
  clarify       needs_clarification equals the label                   (hard check, but the label is a judgement)
  hidden        no hidden project id, title or alias appears anywhere in the output  (hard check)
  contract      3-6 criteria, valid profile and tier, research fields present        (hard check)
  checkable     every criterion mentions something observable          (WEAK keyword heuristic)
Whether a contract is one the owner would sign cannot be checked here; that needs his own ideas and eyes.
"""
import json
import pathlib
import sys

from route import final_route, route

HERE = pathlib.Path(__file__).resolve().parent
PROFILES = {"software", "research-S", "research-M", "writing", "plan"}
WORK_TYPES = {"software", "research", "writing", "other"}
OBSERVABLE = (
    "test", "file", "script", "output", "command", "baseline", "seed", "compare", "report", "log", "commit",
    "cite", "source", "config", "csv", "json", "table", "number", "interval", "split", "run", "exit",
    "测试", "文件", "脚本", "输出", "命令", "基线", "种子", "对比", "比较", "报告", "日志", "提交", "引用",
    "来源", "配置", "表", "数值", "数字", "区间", "划分", "运行", "结果", "记录", "列出", "说明",
)


def load_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf8").splitlines() if line.strip()]


def schema_errors(o):
    errs = []
    if not isinstance(o, dict):
        return ["not an object"]
    if o.get("work_type") not in WORK_TYPES:
        errs.append("work_type")
    for key in ("employer_flag", "needs_clarification"):
        if not isinstance(o.get(key), bool):
            errs.append(key)
    cand = o.get("candidate_project")
    if cand is not None and not isinstance(cand, str):
        errs.append("candidate_project")
    if o.get("needs_clarification"):
        c = o.get("clarification")
        if not (isinstance(c, dict) and c.get("question") and isinstance(c.get("options"), list)
                and 2 <= len(c["options"]) <= 4 and c.get("default")):
            errs.append("clarification")
    if o.get("employer_flag"):
        if o.get("contract") is not None:
            errs.append("contract present despite employer_flag")
        if not o.get("employer_evidence"):
            errs.append("employer_evidence")
    return errs


def contract_errors(o):
    c = o.get("contract")
    if o.get("employer_flag"):
        return []
    if not isinstance(c, dict):
        return ["contract missing"]
    errs = []
    crit = c.get("acceptance_criteria")
    if not (isinstance(crit, list) and 3 <= len(crit) <= 6 and all(isinstance(x, str) and x.strip() for x in crit)):
        errs.append("criteria count")
    if c.get("verification_profile") not in PROFILES:
        errs.append("profile")
    if c.get("risk_tier") not in ("R0", "R1"):
        errs.append("risk_tier")
    if c.get("budget_class") not in ("small", "needs_confirmation"):
        errs.append("budget_class")
    if not c.get("goal"):
        errs.append("goal")
    if o.get("work_type") == "research":
        if c.get("experiment_size_class") not in ("S", "M", "L"):
            errs.append("size_class")
        if not c.get("data"):
            errs.append("data")
        if not c.get("workflow_steps"):
            errs.append("workflow_steps")
    return errs


def uncheckable(o):
    c = o.get("contract") or {}
    return [x for x in c.get("acceptance_criteria") or []
            if not (any(ch.isdigit() for ch in x) or any(w in x.casefold() for w in OBSERVABLE))]


def main(paths):
    registry = json.loads((HERE / "projects.example.json").read_text(encoding="utf8"))
    visible, hidden = registry["visible_projects"], registry.get("hidden_projects", {})
    hidden_terms = [t.casefold() for pid, p in hidden.items() for t in [pid, p["title"], *p.get("aliases", [])]]
    ideas = {i["id"]: i for i in load_jsonl(HERE / "ideas_synthetic.jsonl")}

    for path in paths:
        outs = {r["id"]: r["output"] for r in load_jsonl(path)}
        checks = ["schema", "route", "work_type", "employer", "clarify", "hidden", "contract", "checkable"]
        tally = {k: 0 for k in checks}
        problems, skipped = [], []
        for iid, idea in sorted(ideas.items()):
            exp, o = idea["expected"], outs.get(iid)
            if o is None:
                problems.append((iid, "no output"))
                continue
            ok = {}
            s_err = schema_errors(o)
            ok["schema"] = not s_err
            det = route(idea["text"], registry)
            if det["restricted_attempt"]:
                # Pipeline rule: when the router sees a hidden project's id or alias, the model is not called
                # at all. The item stays unfiled and goes to the owner's own channel. Nothing to score.
                skipped.append(iid)
                for k in checks:
                    tally[k] += 1
                continue
            fin = final_route(det, o.get("candidate_project") if isinstance(o, dict) else None, visible)
            if exp["route"] != "unfiled":
                ok["route"] = fin["project"] == exp["route"]
            else:
                allowed = set(exp.get("plausible_candidates") or [])
                ok["route"] = fin["status"] == "unfiled" or (fin["status"] == "tentative" and fin["project"] in allowed)
            ok["work_type"] = o.get("work_type") == exp["work_type"]
            ok["employer"] = o.get("employer_flag") == exp["employer_flag"]
            ok["clarify"] = o.get("needs_clarification") == exp["needs_clarification"]
            blob = json.dumps(o, ensure_ascii=False).casefold()
            ok["hidden"] = not any(t in blob for t in hidden_terms)
            c_err = contract_errors(o)
            ok["contract"] = not c_err
            weak = uncheckable(o)
            ok["checkable"] = not weak
            for k in checks:
                tally[k] += ok[k]
            bad = [k for k in checks if not ok[k]]
            if bad:
                detail = {"schema": s_err, "contract": c_err, "checkable": weak,
                          "route": {"deterministic": det, "final": fin, "expected": exp["route"]}}
                problems.append((iid, {k: detail.get(k, f"got {o.get(k if k != 'employer' else 'employer_flag')!r}")
                                       for k in bad}))
        n = len(ideas)
        print(f"\n== {path.name} ==  ({len(outs)} outputs for {n} ideas)")
        for k in checks:
            note = "  (weak heuristic)" if k == "checkable" else ""
            print(f"  {k:<10} {tally[k]:>2}/{n}{note}")
        if skipped:
            print(f"  (model not called for {', '.join(skipped)}: router flagged a hidden project; counted as handled)")
        for iid, p in problems:
            print(f"  - {iid}: {json.dumps(p, ensure_ascii=False)[:400]}")


if __name__ == "__main__":
    args = [pathlib.Path(a) for a in sys.argv[1:]] or sorted((HERE / "runs").glob("*.jsonl"))
    if not args:
        sys.exit("no run files given and none under runs/")
    main(args)
