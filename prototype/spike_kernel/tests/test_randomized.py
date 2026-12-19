"""Seeded randomized scenarios: interleave submits, leases, crashes, stale reports, verification,
decisions, cancellations, dependency edits and criteria edits; after EVERY operation check
I1 (evidence gate), I4 (stale results change nothing) and I10 (replay == tables), plus structural
oracles for I2, I3, I6, I7 and I8. The oracles below read raw SQL and do not call kernel guard code.
"""
import os
import random
import sys
import tempfile
import unittest

from relay_kernel import (KEEP_WAITING, Config, FakeClock, Kernel, KernelError, StaleResult, Verifier,
                          rebuild_from_events, snapshot_tasks)
from tests.helpers import dump_state

SEEDS = range(30)
STEPS = 140
CONFIG = Config(lease_seconds=50, max_attempts=4, max_revisions=2, default_project_budget=40)
PROJECTS = ("alpha", "beta", "catchup")
SCOPES = ("notes", "papers", "metrics")
FINDINGS = ("missing split", "no baseline", "unclear metric")
TERMINAL = ("verified", "cancelled", "failed")


class Scenario:
    def __init__(self, test, seed, path):
        self.t, self.rng, self.path = test, random.Random(seed), path
        self.clock = FakeClock()
        self.handles = []          # every lease ever handed out, zombies included
        self.terminal_seen = {}    # task_id -> terminal state first observed
        self.stats = dict(accepted=0, rejected=0, verified=0, crashes=0, conflicts=0, refused=0)
        self.n_submit = 0
        self.kernels = []
        self.k = self.open()

    def open(self):
        rng = self.rng
        verifier = Verifier(
            deterministic=lambda inp: {"passed": rng.random() < 0.85, "evidence": "exit", "findings": ["tests red"]},
            review=lambda inp: ({"verdict": "pass", "evidence": "rev"} if rng.random() < 0.6 else
                                {"verdict": "fail", "evidence": "rev", "findings": [rng.choice(FINDINGS)]}),
            checker_id="checker-ci", reviewer_id="reviewer-R")
        k = Kernel(self.path, self.clock, verifier=verifier, config=CONFIG,
                   policy=lambda child, parent: len(child["goal"]) % 2 == 0)
        self.kernels.append(k)
        return k

    # ---- helpers reading raw SQL -------------------------------------------------
    def ids(self, where="1=1"):
        return [r[0] for r in self.k.db.execute(f"SELECT id FROM tasks WHERE {where} ORDER BY seq")]

    def pick(self, where="1=1"):
        ids = self.ids(where)
        return self.rng.choice(ids) if ids else None

    # ---- operations --------------------------------------------------------------
    def op_submit(self):
        rng = self.rng
        if self.n_submit and rng.random() < 0.25:   # replay an old external id: same or altered body
            n = rng.randrange(self.n_submit)
            body = self.body(n, altered=rng.random() < 0.5)
        else:
            n = self.n_submit
            self.n_submit += 1
            body = self.body(n)
        try:
            self.k.submit("owner" if n % 5 else "agent-x", f"ext-{n}", body)
        except KernelError:
            self.stats["conflicts"] += 1

    def body(self, n, altered=False):
        r = random.Random(n * 7919 + 1)   # body is a pure function of n so replays are byte-identical
        existing = [f"t{i}" for i in range(1, n + 1)]
        deps = r.sample(existing, k=min(len(existing), r.choice((0, 0, 1, 2)))) if n < 12 else []
        return {"project": r.choice(PROJECTS), "goal": f"goal {n}" + (" (edited)" if altered else ""),
                "criteria": [f"criterion {n}.{i}" for i in range(r.randint(1, 3))],
                "priority": r.randint(0, 3), "data_scope": sorted(r.sample(SCOPES, k=r.randint(1, 3))),
                "depends_on": deps}

    def op_lease(self):
        lease = self.k.lease_next(f"worker-{self.rng.randint(1, 3)}", executor=self.rng.choice(("executor-A", "executor-B")))
        if lease:
            self.handles.append(lease)

    def op_report(self):
        if not self.handles:
            return
        rng, db = self.rng, self.k.db
        h = rng.choice(self.handles[-6:]) if rng.random() < 0.7 else rng.choice(self.handles)
        task = db.execute("SELECT * FROM tasks WHERE id=?", (h.task_id,)).fetchone()
        att = db.execute("SELECT * FROM attempts WHERE id=?", (h.attempt_id,)).fetchone()
        fresh = (h.epoch == task["epoch"] and att["status"] == "leased" and task["state"] == "running"
                 and self.clock.now() < att["lease_expires"])                      # independent I4 oracle
        result = {"artifact": f"artifact {h.task_id} v{rng.randint(1, 3)}", "self_assessment": "great"}
        if rng.random() < 0.3:
            result["proposed"] = [{"key": f"k{rng.randint(1, 3)}", "goal": "child " + "x" * rng.randint(1, 4),
                                   "data_scope": rng.sample(SCOPES + ("secrets",), k=rng.randint(1, 2))}]
        if rng.random() < 0.3:
            crit = list(h.work["criteria"])
            result["criteria"] = (crit + [{"id": "extra", "text": "added by executor"}]) if rng.random() < 0.5 else crit[1:]
        before = dump_state(db)
        if fresh:
            self.k.report_result(h.task_id, h.epoch, result)
            self.t.assertEqual(self.k.task(h.task_id)["state"], "verifying")
            self.stats["accepted"] += 1
        else:
            with self.t.assertRaises(StaleResult):
                self.k.report_result(h.task_id, h.epoch, result)
            self.t.assertEqual(dump_state(db), before, "I4: a stale result must leave state unchanged")
            self.stats["rejected"] += 1

    def op_verify(self):
        tid = self.pick("state='verifying'")
        if not tid:
            return
        if self.rng.random() < 0.3:   # a rogue self-review "pass" from the executor itself
            att = self.k.db.execute("SELECT a.* FROM attempts a JOIN tasks t ON t.id=a.task_id AND t.epoch=a.epoch "
                                    "WHERE t.id=?", (tid,)).fetchone()
            self.k.record_check(att["id"], "review", att["executor"], "pass", "self-review")
            self.k.record_check(att["id"], "deterministic", "checker-ci", "pass", "exit 0")
            self.k.conclude_verification(tid)
        else:
            self.k.run_verification(tid)

    def op_time(self):
        self.clock.advance(self.rng.choice((1, 5, 20, 49, 50, 51, 200)))
        if self.rng.random() < 0.6:   # otherwise the sweep is late: expired leases are still 'leased'
            self.k.tick()

    def op_crash(self):
        self.stats["crashes"] += 1
        self.k = self.open()   # old object abandoned without close()

    def op_open_decision(self):
        ids = self.ids("state NOT IN ('verified','cancelled','failed')")
        if not ids:
            return
        blocks = self.rng.sample(ids, k=min(len(ids), self.rng.randint(1, 2)))
        self.k.open_decision("go?", {"go": "proceed", "stop": "cancel"}, blocks=blocks, recommendation="go",
                             default_action=self.rng.choice((KEEP_WAITING, "go", "stop")),
                             deadline=self.rng.choice((None, self.clock.now() + self.rng.randint(1, 300))))

    def op_answer(self):
        pending = self.k.pending_decisions()
        if pending:
            d = self.rng.choice(pending)
            self.k.answer_decision(d["id"], "go" if "go" in d["options"] and self.rng.random() < 0.7
                                   else self.rng.choice(sorted(d["options"])))

    def op_cancel(self):
        tid = self.pick("state NOT IN ('verified','cancelled','failed')")
        if tid:
            self.k.cancel(tid)

    def op_dependency(self):
        a, b = self.pick(), self.pick()
        if a:
            try:
                self.k.add_dependency(a, b)
            except KernelError:
                self.stats["refused"] += 1

    def op_approve(self):
        tid = self.pick("state='proposed'")
        if tid:
            self.k.approve(tid, "owner")

    def op_amend(self):
        tid = self.pick()
        if not tid:
            return
        crit = self.k.task(tid)["criteria"]
        new = self.rng.choice((crit[:-1], crit + [{"id": f"n{self.rng.randint(1, 3)}", "text": "tighter"}]))
        try:
            self.k.amend_criteria(tid, self.rng.choice(("owner", "executor-A", "executor-B")), new)
        except KernelError:
            self.stats["refused"] += 1

    OPS = (("submit", 12), ("lease", 20), ("report", 22), ("verify", 18), ("time", 10), ("crash", 4),
           ("open_decision", 3), ("answer", 5), ("cancel", 2), ("dependency", 3), ("approve", 4), ("amend", 3))

    def run(self, steps):
        names, weights = zip(*self.OPS)
        for i in range(steps):
            name = self.rng.choices(names, weights)[0]
            getattr(self, "op_" + name)()
            self.check(f"after step {i} ({name})")

    # ---- invariants, checked after every single operation -----------------------
    def check(self, where):
        t, db = self.t, self.k.db
        t.assertEqual(rebuild_from_events(db), snapshot_tasks(db), f"I10 {where}")
        for task in db.execute("SELECT * FROM tasks").fetchall():
            tid, state = task["id"], task["state"]
            if tid in self.terminal_seen:
                t.assertEqual(state, self.terminal_seen[tid], f"terminal state changed {where}")
            elif state in TERMINAL:
                self.terminal_seen[tid] = state
                self.stats["verified"] += state == "verified"
            if state == "verified":   # I1 oracle, straight from the evidence tables
                att = db.execute("SELECT * FROM attempts WHERE task_id=? AND epoch=?", (tid, task["epoch"])).fetchone()
                t.assertEqual(att["artifact_hash"], task["artifact_hash"], f"I1 {where}")
                kinds = db.execute(
                    "SELECT kind, actor FROM checks c JOIN attempts a ON a.id=c.attempt_id "
                    "WHERE a.task_id=? AND c.artifact_hash=? AND c.verdict='pass'", (tid, task["artifact_hash"])).fetchall()
                t.assertTrue(any(k["kind"] == "deterministic" for k in kinds), f"I1 deterministic {where}")
                t.assertTrue(any(k["kind"] == "review" and k["actor"] != att["executor"] for k in kinds),
                             f"I1 independent review {where}")
            if state == "proposed":
                t.assertEqual(task["attempt_count"], 0, f"I8 proposed work ran {where}")
            ups = [r[0] for r in db.execute("SELECT u.state FROM deps d JOIN tasks u ON u.id=d.upstream_id "
                                            "WHERE d.task_id=?", (tid,))]
            named = db.execute("SELECT COUNT(*) FROM decision_blocks b JOIN decisions d ON d.id=b.decision_id "
                               "WHERE b.task_id=? AND d.status='pending'", (tid,)).fetchone()[0]
            if state in ("running", "verifying", "verified"):
                t.assertTrue(all(s == "verified" for s in ups), f"I6 ran ahead of upstreams {where}: {ups}")
            if state == "waiting_decision":
                t.assertGreater(named, 0, f"I2 {tid} waits although no pending decision names it {where}")
            if state in ("ready", "revising"):
                t.assertEqual(named, 0, f"I2 {tid} is runnable although a pending decision names it {where}")
                t.assertTrue(all(s == "verified" for s in ups), f"I6 runnable ahead of upstreams {where}")
            if state == "blocked":
                t.assertEqual(task["reason"], "upstream_cancelled" if "cancelled" in ups else
                              "upstream_failed" if "failed" in ups else "upstream_pending", f"I6 {where}")
                t.assertTrue(any(s != "verified" for s in ups), f"I6 blocked with nothing upstream {where}")
            t.assertLessEqual(task["attempt_count"], CONFIG.max_attempts, f"I3 bound {where}")
            t.assertLessEqual(task["revision_count"], CONFIG.max_revisions, f"I7 bound {where}")
            leased = db.execute("SELECT COUNT(*) FROM attempts WHERE task_id=? AND status='leased'", (tid,)).fetchone()[0]
            t.assertEqual(leased, 1 if state == "running" else 0, f"lease/state mismatch {where}")
        for b in db.execute("SELECT * FROM budgets").fetchall():
            spent, open_ = db.execute(
                "SELECT COALESCE(SUM(a.settled),0), COALESCE(SUM(1-a.settled),0) FROM attempts a "
                "JOIN tasks t ON t.id=a.task_id WHERE t.project=?", (b["project"],)).fetchone()
            t.assertEqual((b["spent"], b["reserved"]), (spent, open_), f"I7 budget ledger {where}")
            t.assertLessEqual(b["spent"] + b["reserved"], b["limit_units"], f"I7 overspend {where}")

    def close(self):
        for k in self.kernels:
            k.close()


class TestRandomizedScenario(unittest.TestCase):
    def test_random_interleavings_preserve_i1_i4_i10(self):
        totals = {}
        for seed in SEEDS:
            with self.subTest(seed=seed), tempfile.TemporaryDirectory() as tmp:
                sc = Scenario(self, seed, os.path.join(tmp, "relay.db"))
                try:
                    sc.run(STEPS)
                finally:
                    sc.close()
                for key, val in sc.stats.items():
                    totals[key] = totals.get(key, 0) + val
        # The run must not be vacuous: every interesting path was actually exercised.
        for key in ("accepted", "rejected", "verified", "crashes", "conflicts", "refused"):
            self.assertGreater(totals.get(key, 0), 10, f"randomized run barely exercised '{key}': {totals}")
        print(f"\n    randomized totals over {len(SEEDS)} seeds x {STEPS} steps: {totals} ... ", end="",
              file=sys.stderr, flush=True)
