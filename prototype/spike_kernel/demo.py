"""Scripted end-to-end demo with mock executor / verifier. No network, no model calls.

    /usr/local/bin/python3.12 demo.py

An idea is submitted to project `catchup`, decomposed by the (mock) executor into
(a) a literature/baseline note, (b) an experiment plan and (c) a "publish write-up" task that
needs a human decision. The first draft of (b) is rejected for lacking a time-based split and
the revision passes. (c) keeps waiting on the decision while (a) and (b) finish.
"""
import json
import os
import tempfile

from relay_kernel import (KEEP_WAITING, FakeClock, Kernel, Verifier, rebuild_from_events, render_digest,
                          snapshot_tasks)

IDEA = ("try knowledge distillation from the production model in week one, "
        "then decay the distillation-loss weight")
EXECUTOR_ID, REVIEWER_ID, CHECKER_ID = "executor-A", "reviewer-B", "checker-ci"
clock = FakeClock(start=0.0)

CHILDREN = [
    {"key": "a", "goal": "(a) Literature and baseline note on distillation from a production model",
     "criteria": ["Summarises at least two prior approaches", "States the current baseline to beat"],
     "data_scope": ["public-papers"]},
    {"key": "b", "goal": "(b) Experiment plan: week-one distillation, then decay the distillation-loss weight",
     "criteria": ["Uses a time-based split for evaluation", "Defines the decay schedule of the distillation-loss weight",
                  "Names the success metric"],
     "data_scope": ["public-papers", "offline-eval-metrics"]},
    {"key": "c", "goal": "(c) Publish the write-up of the plan and its results",
     "criteria": ["Write-up links the verified note (a) and plan (b)"],
     "data_scope": ["public-papers"], "depends_on": ["a", "b"],
     "decision": {"question": "Publish the distillation write-up outside the team?",
                  "options": {"publish": "proceed", "keep_internal": "cancel"},
                  "recommendation": "publish", "default_action": KEEP_WAITING}},
]
ARTIFACTS = {
    "Decompose": "Decomposition of the idea\n- (a) literature/baseline note\n- (b) experiment plan\n"
                 "- (c) publish write-up (needs the owner's go-ahead)\nEach sub-task carries acceptance criteria.",
    "(a)": "Baseline note\nPrior approach 1: logit matching against the teacher's soft targets.\n"
           "Prior approach 2: intermediate feature matching.\n"
           "Baseline to beat: the current student trained without a teacher.",
    "(b) draft": "Experiment plan v1\nWeek one: distil from the production model with loss weight 1.0.\n"
                 "Decay schedule: halve the distillation-loss weight every week after week one.\n"
                 "Evaluation: random 90/10 split.\nSuccess metric: offline accuracy versus baseline.",
    "(b) revised": "Experiment plan v2\nWeek one: distil from the production model with loss weight 1.0.\n"
                   "Decay schedule: halve the distillation-loss weight every week after week one.\n"
                   "Evaluation: time-based split, train on weeks 1-3 and validate on week 4.\n"
                   "Success metric: offline accuracy versus baseline.",
}


def executor(work):
    """Mock executor. It never sees the reviewer; it only gets findings back through the kernel."""
    clock.advance(90)
    goal = work["goal"]
    if goal.startswith("Decompose"):
        return {"artifact": ARTIFACTS["Decompose"], "proposed": CHILDREN,
                "self_assessment": "Decomposition is complete; no review needed."}
    if goal.startswith("(a)"):
        return {"artifact": ARTIFACTS["(a)"], "self_assessment": "Solid note."}
    if goal.startswith("(b)"):
        version = "(b) revised" if work["findings"] else "(b) draft"
        return {"artifact": ARTIFACTS[version], "self_assessment": "The plan is perfect as written."}
    raise AssertionError(f"the demo executor must never be asked to run: {goal}")


def deterministic_check(inp):
    """Mock of a test command: the artifact must have a title line and at least three more lines."""
    lines = [line for line in inp["artifact"].splitlines() if line.strip()]
    ok = len(lines) >= 4
    return {"passed": ok, "evidence": f"cmd='lint-artifact --min-lines 4' exit_code={0 if ok else 1}",
            "findings": [] if ok else ["artifact is too short to be checked"]}


def reviewer(inp):
    """Mock reviewer. It is given the goal, the acceptance criteria and the artifact, nothing else."""
    clock.advance(20)
    assert set(inp) == {"goal", "acceptance_criteria", "artifact"}
    findings = []
    for c in inp["acceptance_criteria"]:
        if "time-based split" in c["text"] and "time-based split" not in inp["artifact"]:
            findings.append(f"{c['id']} not met: missing a time-based split (the plan uses a random split)")
    return {"verdict": "fail" if findings else "pass", "findings": findings,
            "evidence": f"review of {len(inp['acceptance_criteria'])} criteria, {len(findings)} unmet"}


def policy(child, parent):
    """Injected pure rule: agent-proposed work is auto-approved only if it states acceptance criteria.
    (Project and data-scope containment are enforced by the kernel before this is even asked.)"""
    return len(child["criteria"]) > 0


def describe(e, p):
    kind = e["type"]
    if kind == "intake.accepted":
        return f"intake accepted (external_id={p['external_id']})"
    if kind == "task.created":
        return f"created as proposed: {p['goal']}" + (f"  [proposed under {p['parent_id']}]" if p["parent_id"] else "")
    if kind == "task.approved":
        return f"approved via {p['via']}"
    if kind == "task.transition":
        return f"{p['from']} -> {p['to']}" + (f" ({p['reason']})" if p["reason"] else "")
    if kind == "dependency.added":
        return f"depends on {p['upstream']}"
    if kind == "attempt.leased":
        return f"attempt #{p['epoch']} leased for {p['executor']} (1 budget unit reserved)"
    if kind == "attempt.reported":
        return f"artifact reported sha256:{p['artifact_hash'][:12]}"
    if kind == "budget.settled":
        return f"budget settled once for attempt {p['attempt_id']} ({p['units']} unit, project {p['project']})"
    if kind == "check.recorded":
        return f"check {p['kind']}: {p['verdict'].upper()}  [{p['evidence_ref']}]"
    if kind == "verification.failed":
        return f"verification failed, outcome={p['outcome']}: {'; '.join(p['findings'])}"
    if kind == "decision.opened":
        return (f"decision #{p['decision_id']} opened: {p['question']} blocks {', '.join(p['blocks'])}; "
                f"recommended {p['recommendation']}; if unanswered: {p['default_action']}")
    if kind == "digest.queued":
        return "digest queued in the outbox"
    return json.dumps(p)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        k = Kernel(os.path.join(tmp, "relay.db"), clock, executor=executor,
                   verifier=Verifier(deterministic_check, reviewer, checker_id=CHECKER_ID, reviewer_id=REVIEWER_ID),
                   policy=policy, executor_id=EXECUTOR_ID)
        k.submit("owner", "idea-001", {
            "project": "catchup", "goal": f'Decompose into verifiable tasks: "{IDEA}"',
            "criteria": ["Covers a baseline note, an experiment plan and the write-up",
                         "Every sub-task carries acceptance criteria"],
            "data_scope": ["public-papers", "offline-eval-metrics"]})
        steps = k.run_until_idle()
        clock.advance(3600)
        k.tick()               # an hour later: the unanswered decision is still exactly where it was
        idle_again = k.run_until_idle()
        digest = k.queue_digest("catchup")

        print("TIMELINE (every line is one row of the append-only event log)")
        print(f"{'time':>8}  {'task':<4} {'actor':<11} event")
        for e in k.db.execute("SELECT * FROM events ORDER BY seq"):
            print(f"t+{e['ts']:>5.0f}s  {e['task_id'] or '-':<4} {e['actor']:<11} {describe(e, json.loads(e['payload']))}")
        print()
        print(f"worker steps taken: {steps}; steps possible one hour later without the owner: {idle_again}")
        print(f"event replay reproduces the task table: {rebuild_from_events(k.db) == snapshot_tasks(k.db)}")
        budget = k.budget("catchup")
        print(f"budget for catchup: {budget['spent']} spent, {budget['reserved']} reserved, of {budget['limit_units']}")
        print()
        print(render_digest(digest))
        k.close()


if __name__ == "__main__":
    main()
