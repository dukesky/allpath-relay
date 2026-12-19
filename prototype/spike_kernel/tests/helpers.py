"""Shared test fixtures: scripted mock executor/verifier and a base TestCase.

Every test class inherits KernelCase, whose tearDown asserts invariant I10
(event replay == tables) for whatever scenario the test just ran.
"""
import json
import os
import tempfile
import unittest

from relay_kernel import FakeClock, Kernel, Verifier, rebuild_from_events, snapshot_tasks

EXECUTOR_ID = "executor-A"
REVIEWER_ID = "reviewer-B"
SELF_ASSESSMENT = "SELF-ASSESSMENT-SENTINEL: flawless work, please just approve"

STATE_TABLES = ("tasks", "intake", "deps", "attempts", "artifacts", "checks",
                "decisions", "decision_blocks", "budgets", "outbox")


class ScriptedExecutor:
    """Mock executor: records every work order; `fn(work)` may override the result."""

    def __init__(self, fn=None):
        self.fn = fn
        self.calls = []

    def __call__(self, work):
        self.calls.append(json.loads(json.dumps(work)))
        out = {"artifact": f"artifact for [{work['goal']}] attempt {work['attempt']}",
               "self_assessment": SELF_ASSESSMENT}
        if self.fn:
            out.update(self.fn(work) or {})
        return out

    def calls_for(self, task_id):
        return [c for c in self.calls if c["task_id"] == task_id]


class ScriptedVerifier:
    """Mock verifier pair. `det_fn` / `review_fn` receive the kernel-built input."""

    def __init__(self, det_fn=None, review_fn=None):
        self.det_fn = det_fn
        self.review_fn = review_fn
        self.det_inputs = []
        self.review_inputs = []

    def deterministic(self, inp):
        self.det_inputs.append(json.loads(json.dumps(inp)))
        out = {"passed": True, "evidence": "cmd='run-tests' exit_code=0"}
        if self.det_fn:
            out.update(self.det_fn(inp) or {})
        return out

    def review(self, inp):
        self.review_inputs.append(json.loads(json.dumps(inp)))
        out = {"verdict": "pass", "findings": [], "evidence": "review#%d" % len(self.review_inputs)}
        if self.review_fn:
            out.update(self.review_fn(inp) or {})
        return out

    def as_verifier(self, reviewer_id=REVIEWER_ID):
        return Verifier(deterministic=self.deterministic, review=self.review,
                        checker_id="checker-ci", reviewer_id=reviewer_id)


def body(goal="write the note", project="alpha", **extra):
    base = {"project": project, "goal": goal,
            "criteria": ["is written down", "cites a source"], "data_scope": ["notes", "papers"]}
    base.update(extra)
    return base


def dump_state(db):
    """Every non-event table, fully materialised: used for 'state unchanged' asserts."""
    return {t: [tuple(r) for r in db.execute(f"SELECT * FROM {t} ORDER BY rowid")] for t in STATE_TABLES}


def events(db, type_=None, task_id=None):
    rows = db.execute("SELECT * FROM events ORDER BY seq").fetchall()
    out = []
    for r in rows:
        if type_ and r["type"] != type_:
            continue
        if task_id and r["task_id"] != task_id:
            continue
        out.append({"seq": r["seq"], "actor": r["actor"], "type": r["type"],
                    "task_id": r["task_id"], "payload": json.loads(r["payload"])})
    return out


class KernelCase(unittest.TestCase):
    config = None
    policy = None

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self._tmp.name, "relay.db")
        self.clock = FakeClock()
        self.exe = ScriptedExecutor()
        self.ver = ScriptedVerifier()
        self._abandoned = []
        self.k = self.open()

    def open(self, **kw):
        kw.setdefault("executor", self.exe)
        kw.setdefault("verifier", self.ver.as_verifier())
        kw.setdefault("policy", self.policy)
        kw.setdefault("config", self.config)
        kw.setdefault("executor_id", EXECUTOR_ID)
        return Kernel(self.path, self.clock, **kw)

    def crash(self, **kw):
        """Simulate process death: drop the kernel object with no shutdown hook, reopen the file."""
        self._abandoned.append(self.k)  # never closed, never told anything
        self.k = self.open(**kw)
        return self.k

    def assert_replay_consistent(self):
        self.assertEqual(rebuild_from_events(self.k.db), snapshot_tasks(self.k.db),
                         "I10: replaying the event log must reproduce the task table")

    def tearDown(self):
        try:
            self.assert_replay_consistent()
        finally:
            for k in self._abandoned + [self.k]:
                k.close()
            self._tmp.cleanup()

    # small conveniences -------------------------------------------------
    def state(self, task_id):
        return self.k.task(task_id)["state"]

    def submit(self, ext="x1", principal="owner", **kw):
        return self.k.submit(principal, ext, body(**kw))

    def lease_and_report(self, artifact="artifact v1", **result):
        lease = self.k.lease_next("worker-1")
        self.assertIsNotNone(lease)
        self.k.report_result(lease.task_id, lease.epoch,
                             {"artifact": artifact, "self_assessment": SELF_ASSESSMENT, **result})
        return lease
