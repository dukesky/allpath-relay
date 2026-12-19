"""I9. Acceptance-criteria ratchet: executors may only add; only `owner` may loosen."""
from relay_kernel import NotAuthorized, RatchetViolation
from tests.helpers import EXECUTOR_ID, REVIEWER_ID, KernelCase, dump_state, events

ORIGINAL = [{"id": "c1", "text": "is written down"}, {"id": "c2", "text": "cites a source"}]
EXTRA = {"id": "c3", "text": "states the time-based split"}


class TestI9CriteriaRatchet(KernelCase):
    def test_executor_may_add_criteria_with_its_result(self):
        self.exe.fn = lambda work: {"criteria": work["criteria"] + [EXTRA]}
        t = self.submit()
        self.k.run_until_idle()
        self.assertEqual(self.k.task(t)["criteria"], ORIGINAL + [EXTRA])
        self.assertEqual(self.ver.review_inputs[0]["acceptance_criteria"], ORIGINAL + [EXTRA])
        self.assertEqual(self.state(t), "verified")
        self.assertEqual(len(events(self.k.db, "criteria.added", t)), 1)

    def test_executor_deleting_a_criterion_is_rejected_and_logged(self):
        self.exe.fn = lambda work: {"criteria": [work["criteria"][0]]}
        t = self.submit()
        self.k.run_until_idle()
        self.assertEqual(self.k.task(t)["criteria"], ORIGINAL)
        rejected = events(self.k.db, "criteria.change_rejected", t)
        self.assertEqual(len(rejected), 1)
        self.assertEqual(rejected[0]["actor"], EXECUTOR_ID)
        self.assertEqual(rejected[0]["payload"]["violations"], ["c2"])
        self.assertEqual(self.ver.review_inputs[0]["acceptance_criteria"], ORIGINAL)  # judged on the real bar

    def test_executor_editing_a_criterion_is_rejected_even_alongside_an_addition(self):
        watered = [ORIGINAL[0], {"id": "c2", "text": "cites a source (optional)"}, EXTRA]
        self.exe.fn = lambda work: {"criteria": watered}
        t = self.submit()
        self.k.run_until_idle()
        self.assertEqual(self.k.task(t)["criteria"], ORIGINAL)
        self.assertEqual(len(events(self.k.db, "criteria.change_rejected", t)), 1)
        self.assertEqual(events(self.k.db, "criteria.added", t), [])

    def test_direct_amendment_by_the_leased_executor(self):
        t = self.submit()
        self.k.lease_next("worker-1")
        self.k.amend_criteria(t, EXECUTOR_ID, ORIGINAL + [EXTRA])
        self.assertEqual(self.k.task(t)["criteria"], ORIGINAL + [EXTRA])
        before = dump_state(self.k.db)
        with self.assertRaises(RatchetViolation):
            self.k.amend_criteria(t, EXECUTOR_ID, ORIGINAL)  # tries to take the new one back out
        with self.assertRaises(RatchetViolation):
            self.k.amend_criteria(t, EXECUTOR_ID, [])
        self.assertEqual(dump_state(self.k.db), before)
        self.assertEqual(len(events(self.k.db, "criteria.change_rejected", t)), 2)

    def test_an_agent_may_not_touch_another_tasks_criteria(self):
        t = self.submit()
        with self.assertRaises(NotAuthorized):  # nobody holds a lease on t
            self.k.amend_criteria(t, EXECUTOR_ID, ORIGINAL + [EXTRA])
        self.k.lease_next("worker-1")
        with self.assertRaises(NotAuthorized):  # the reviewer is not this task's executor
            self.k.amend_criteria(t, REVIEWER_ID, ORIGINAL + [EXTRA])
        self.assertEqual(self.k.task(t)["criteria"], ORIGINAL)

    def test_only_the_owner_may_loosen(self):
        t = self.submit()
        self.k.amend_criteria(t, "owner", [ORIGINAL[0]])
        self.assertEqual(self.k.task(t)["criteria"], [ORIGINAL[0]])
        replaced = events(self.k.db, "criteria.replaced", t)
        self.assertEqual([e["actor"] for e in replaced], ["owner"])

    def test_evidence_gathered_under_old_criteria_stops_counting_when_criteria_change(self):
        t = self.submit()
        lease = self.lease_and_report()
        self.k.record_check(lease.attempt_id, "deterministic", "checker-ci", "pass", "exit_code=0")
        self.k.record_check(lease.attempt_id, "review", REVIEWER_ID, "pass", "review#1")
        self.assertEqual(self.k.evidence_gaps(t), [])
        self.k.amend_criteria(t, "owner", ORIGINAL + [EXTRA])  # the bar moved after the checks ran
        self.assertEqual(self.k.evidence_gaps(t),
                         ["no_passing_deterministic_check", "no_passing_independent_review"])
        self.assertNotEqual(self.k.conclude_verification(t), "verified")

    def test_criteria_of_a_verified_task_are_frozen(self):
        t = self.submit()
        self.k.run_until_idle()
        with self.assertRaises(Exception):
            self.k.amend_criteria(t, "owner", [])
        self.assertEqual(self.k.task(t)["criteria"], ORIGINAL)
