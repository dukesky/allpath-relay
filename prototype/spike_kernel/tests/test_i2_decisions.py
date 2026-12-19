"""I2. Decisions do not block unrelated work and only ever resolve to their declared default."""
from relay_kernel import KEEP_WAITING, KernelError, NotAuthorized
from tests.helpers import EXECUTOR_ID, KernelCase, body, events

OPTIONS = {"ship": "proceed", "drop": "cancel"}


class TestI2Decisions(KernelCase):
    def test_pending_decision_blocks_only_its_own_tasks(self):
        a = self.submit(ext="a", goal="A needs a human")
        b = self.submit(ext="b", goal="B same project")
        c = self.submit(ext="c", goal="C other project", project="beta")
        d = self.k.open_decision("Ship A?", OPTIONS, blocks=[a], recommendation="ship")
        self.assertEqual(self.state(a), "waiting_decision")
        self.assertEqual((self.state(b), self.state(c)), ("ready", "ready"))
        self.k.run_until_idle()
        self.assertEqual(self.state(b), "verified")
        self.assertEqual(self.state(c), "verified")
        self.assertEqual(self.state(a), "waiting_decision")
        self.assertEqual(self.exe.calls_for(a), [])
        self.assertEqual(self.k.decision(d)["status"], "pending")

    def test_work_that_arrives_or_is_re_parked_while_a_decision_is_pending_still_flows(self):
        a = self.submit(ext="a", goal="A needs a human")
        d = self.k.open_decision("Ship A?", OPTIONS, blocks=[a], recommendation="ship")
        # Everything below is parked by the kernel AFTER the decision exists.
        verdicts = iter([{"verdict": "fail", "findings": ["redo"]}] + [{"verdict": "pass"}] * 9)
        self.ver.review_fn = lambda inp: next(verdicts)
        late = self.submit(ext="late", goal="submitted later, same project")
        elsewhere = self.submit(ext="else", goal="submitted later, other project", project="beta")
        downstream = self.k.submit("owner", "down", body(goal="depends on late", depends_on=[late]))
        self.assertEqual(self.state(late), "ready")
        self.k.step()                                    # `late` fails review once and is re-parked
        self.assertEqual(self.state(late), "revising")
        self.k.lease_next("worker-9")                    # ...is leased again, and the worker dies
        self.crash()
        self.clock.advance(10_000)
        self.k.tick()
        self.assertEqual(self.state(late), "revising")   # re-parked after the lost lease
        self.k.run_until_idle()
        self.assertEqual([self.state(t) for t in (late, elsewhere, downstream)], ["verified"] * 3)
        self.assertEqual(self.state(a), "waiting_decision")
        self.assertEqual(self.k.decision(d)["status"], "pending")
        waiting = [r[0] for r in self.k.db.execute("SELECT id FROM tasks WHERE state='waiting_decision'")]
        self.assertEqual(waiting, [a])

    def test_default_keep_waiting_never_resolves_however_long_we_wait(self):
        a = self.submit(ext="a")
        d = self.k.open_decision("Ship A?", OPTIONS, blocks=[a], recommendation="ship",
                                 default_action=KEEP_WAITING, deadline=self.clock.now() + 60)
        for _ in range(50):
            self.clock.advance(86_400)
            self.k.tick()
            self.k.run_until_idle()
        self.assertEqual(self.k.decision(d)["status"], "pending")
        self.assertIsNone(self.k.decision(d)["answer"])
        self.assertEqual(self.state(a), "waiting_decision")
        self.assertEqual(events(self.k.db, "decision.defaulted"), [])

    def test_no_deadline_means_no_auto_resolution_even_with_a_concrete_default(self):
        a = self.submit(ext="a")
        d = self.k.open_decision("Ship A?", OPTIONS, blocks=[a], default_action="drop")
        self.clock.advance(10 ** 9)
        self.k.tick()
        self.assertEqual(self.k.decision(d)["status"], "pending")
        self.assertEqual(self.state(a), "waiting_decision")

    def test_deadline_resolves_to_the_declared_default_not_the_recommendation(self):
        a = self.submit(ext="a")
        d = self.k.open_decision("Ship A?", OPTIONS, blocks=[a], recommendation="ship",
                                 default_action="drop", deadline=self.clock.now() + 60)
        self.clock.advance(59)
        self.k.tick()
        self.assertEqual(self.k.decision(d)["status"], "pending")  # not before the deadline
        self.clock.advance(1)
        self.k.tick()
        dec = self.k.decision(d)
        self.assertEqual((dec["status"], dec["answer"]), ("defaulted", "drop"))
        self.assertEqual(self.state(a), "cancelled")
        self.assertEqual(self.exe.calls, [])

    def test_owner_answer_releases_the_task(self):
        a = self.submit(ext="a")
        d = self.k.open_decision("Ship A?", OPTIONS, blocks=[a], recommendation="ship")
        self.k.answer_decision(d, "ship")
        self.assertEqual(self.state(a), "ready")
        self.k.run_until_idle()
        self.assertEqual(self.state(a), "verified")

    def test_task_stays_waiting_until_every_blocking_decision_is_resolved(self):
        a = self.submit(ext="a")
        d1 = self.k.open_decision("Q1?", OPTIONS, blocks=[a])
        d2 = self.k.open_decision("Q2?", OPTIONS, blocks=[a])
        self.k.answer_decision(d1, "ship")
        self.assertEqual(self.state(a), "waiting_decision")
        self.k.answer_decision(d2, "ship")
        self.assertEqual(self.state(a), "ready")

    def test_only_the_owner_may_answer(self):
        a = self.submit(ext="a")
        d = self.k.open_decision("Ship A?", OPTIONS, blocks=[a])
        with self.assertRaises(NotAuthorized):
            self.k.answer_decision(d, "ship", principal=EXECUTOR_ID)
        self.assertEqual(self.k.decision(d)["status"], "pending")
        self.assertEqual(self.state(a), "waiting_decision")
        self.assertEqual(len(events(self.k.db, "decision.answer_rejected")), 1)

    def test_default_must_be_keep_waiting_or_a_declared_option(self):
        a = self.submit(ext="a")
        with self.assertRaises(KernelError):
            self.k.open_decision("Ship A?", OPTIONS, blocks=[a], default_action="yolo")
        with self.assertRaises(KernelError):
            self.k.open_decision("Ship A?", {"ship": "mark_verified"}, blocks=[a])
        self.assertEqual(self.state(a), "ready")
