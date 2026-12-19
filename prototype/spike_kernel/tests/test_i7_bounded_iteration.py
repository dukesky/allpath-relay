"""I7. Bounded revise loops, same-failure escalation, reserve-then-settle-once budget."""
from relay_kernel import KEEP_WAITING, Config, StaleResult
from tests.helpers import KernelCase, events


def always_fail_differently():
    n = iter(range(1, 1000))
    return lambda inp: {"verdict": "fail", "findings": [f"new problem #{next(n)}"]}


class TestI7BoundedIteration(KernelCase):
    config = Config(lease_seconds=100)

    def test_default_is_one_draft_plus_two_revisions(self):
        self.ver.review_fn = always_fail_differently()
        t = self.submit()
        self.k.run_until_idle()
        task = self.k.task(t)
        self.assertEqual(len(self.exe.calls), 3)
        self.assertEqual((task["state"], task["reason"], task["revision_count"]),
                         ("failed", "revision_limit", 2))
        self.assertEqual([c["attempt"] for c in self.exe.calls], [1, 2, 3])
        self.assertEqual(self.exe.calls[2]["findings"], ["new problem #2"])  # latest findings only

    def test_revision_limit_is_configurable(self):
        for limit, expected_runs in ((0, 1), (1, 2), (4, 5)):
            with self.subTest(max_revisions=limit):
                self.k.close()
                self.exe.calls.clear()
                self.ver.review_fn = always_fail_differently()
                self.k = self.open(config=Config(max_revisions=limit, max_attempts=50))
                t = self.submit(ext=f"limit-{limit}", goal=f"goal {limit}")
                self.k.run_until_idle()
                self.assertEqual(len(self.exe.calls), expected_runs)
                self.assertEqual(self.k.task(t)["reason"], "revision_limit")

    def test_same_failure_fingerprint_twice_escalates_instead_of_looping(self):
        self.ver.review_fn = lambda inp: {"verdict": "fail", "findings": ["missing time-based split"]}
        t = self.submit()
        self.k.run_until_idle()
        self.assertEqual(len(self.exe.calls), 2)  # draft + one revision, then stop
        self.assertEqual(self.state(t), "waiting_decision")
        pending = self.k.pending_decisions()
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["blocks"], [t])
        self.assertEqual(pending[0]["default_action"], KEEP_WAITING)
        outcomes = [e["payload"]["outcome"] for e in events(self.k.db, "verification.failed", t)]
        self.assertEqual(outcomes, ["revise", "escalate"])
        for _ in range(5):  # nothing loops while the human has not answered
            self.clock.advance(10_000)
            self.k.tick()
            self.k.run_until_idle()
        self.assertEqual(len(self.exe.calls), 2)

    def test_escalation_answered_retry_gives_exactly_one_more_bounded_run(self):
        self.ver.review_fn = lambda inp: {"verdict": "fail", "findings": ["missing time-based split"]}
        t = self.submit()
        self.k.run_until_idle()
        self.k.answer_decision(self.k.pending_decisions()[0]["id"], "retry")
        self.assertEqual(self.state(t), "revising")
        self.k.run_until_idle()
        task = self.k.task(t)
        self.assertEqual(len(self.exe.calls), 3)  # still within 1 + max_revisions
        self.assertEqual((task["state"], task["reason"]), ("failed", "revision_limit"))

    def test_escalation_answered_abandon_cancels(self):
        self.ver.review_fn = lambda inp: {"verdict": "fail", "findings": ["missing time-based split"]}
        t = self.submit()
        self.k.run_until_idle()
        self.k.answer_decision(self.k.pending_decisions()[0]["id"], "abandon")
        self.assertEqual(self.state(t), "cancelled")

    def test_budget_is_reserved_before_an_attempt_runs(self):
        tasks = [self.submit(ext=f"x{i}", goal=f"goal {i}") for i in range(3)]
        self.k.set_budget("alpha", 2)
        lease = self.k.lease_next("worker-1")
        self.assertEqual(self.k.budget("alpha"), {"limit_units": 2, "reserved": 1, "spent": 0})
        self.k.report_result(lease.task_id, lease.epoch, {"artifact": "a"})
        self.assertEqual(self.k.budget("alpha"), {"limit_units": 2, "reserved": 0, "spent": 1})
        self.k.run_until_idle()
        self.assertEqual(self.k.budget("alpha"), {"limit_units": 2, "reserved": 0, "spent": 2})
        self.assertEqual([self.state(t) for t in tasks], ["verified", "verified", "ready"])
        self.assertIsNone(self.k.lease_next("worker-1"))  # no budget, no attempt
        self.assertEqual(self.k.task(tasks[2])["attempt_count"], 0)

    def test_an_attempt_is_settled_exactly_once_across_crash_recovery(self):
        t = self.submit()
        zombie = self.k.lease_next("worker-1")
        self.assertEqual(self.k.budget("alpha")["reserved"], 1)
        self.crash()
        self.clock.advance(100)
        self.k.tick()
        self.k.tick()  # sweeping twice must not charge twice
        self.assertEqual((self.k.budget("alpha")["reserved"], self.k.budget("alpha")["spent"]), (0, 1))
        with self.assertRaises(StaleResult):  # the zombie wakes up and reports
            self.k.report_result(t, zombie.epoch, {"artifact": "zombie"})
        with self.k._tx():
            self.assertFalse(self.k._settle_budget(zombie.attempt_id, "test"))  # explicit double-settle
        self.assertEqual(self.k.budget("alpha")["spent"], 1)

        self.k.run_until_idle()
        self.assertEqual(self.state(t), "verified")
        budget = self.k.budget("alpha")
        self.assertEqual((budget["reserved"], budget["spent"]), (0, 2))
        settled = [e["payload"]["attempt_id"] for e in events(self.k.db, "budget.settled")]
        attempt_ids = [r[0] for r in self.k.db.execute("SELECT id FROM attempts ORDER BY id")]
        self.assertEqual(sorted(settled), attempt_ids)  # one settlement per attempt, no duplicates
        self.assertEqual(self.k.db.execute("SELECT SUM(settled) FROM attempts").fetchone()[0], budget["spent"])
