"""I4. Stale results (old epoch / expired lease) are rejected and leave state unchanged."""
from relay_kernel import Config, StaleResult
from tests.helpers import KernelCase, dump_state, events

RESULT = {"artifact": "late artifact", "self_assessment": "sorry I am late"}


class TestI4StaleResults(KernelCase):
    config = Config(lease_seconds=100)

    def assert_rejected_and_unchanged(self, task_id, epoch, reason):
        before = dump_state(self.k.db)
        n_events = len(events(self.k.db))
        with self.assertRaises(StaleResult):
            self.k.report_result(task_id, epoch, RESULT)
        self.assertEqual(dump_state(self.k.db), before)
        evs = events(self.k.db)
        self.assertEqual(len(evs), n_events + 1)  # exactly one new event: the logged refusal
        self.assertEqual(evs[-1]["type"], "result.rejected")
        self.assertEqual(evs[-1]["payload"]["reason"], reason)

    def test_old_epoch_is_rejected_after_the_task_was_re_leased(self):
        t = self.submit()
        old = self.k.lease_next("worker-1")
        self.clock.advance(100)
        self.k.tick()
        new = self.k.lease_next("worker-2")
        self.assertEqual((old.epoch, new.epoch), (1, 2))
        self.assert_rejected_and_unchanged(t, old.epoch, "stale_epoch")
        self.assertEqual(self.state(t), "running")
        self.k.report_result(t, new.epoch, {"artifact": "fresh"})  # the current holder still works
        self.assertEqual(self.state(t), "verifying")

    def test_report_after_lease_expiry_is_rejected_even_before_any_sweep(self):
        t = self.submit()
        lease = self.k.lease_next("worker-1")
        self.clock.advance(100)  # exactly at expiry, no tick() yet
        self.assert_rejected_and_unchanged(t, lease.epoch, "lease_expired")
        self.assertEqual(self.state(t), "running")

    def test_report_just_before_expiry_is_accepted(self):
        t = self.submit()
        lease = self.k.lease_next("worker-1")
        self.clock.advance(99.9)
        self.k.report_result(t, lease.epoch, RESULT)
        self.assertEqual(self.state(t), "verifying")

    def test_duplicate_report_is_rejected(self):
        t = self.submit()
        lease = self.k.lease_next("worker-1")
        self.k.report_result(t, lease.epoch, {"artifact": "first"})
        self.assert_rejected_and_unchanged(t, lease.epoch, "attempt_not_active")
        self.assertEqual(self.k.task(t)["artifact_hash"],
                         self.k.db.execute("SELECT artifact_hash FROM attempts").fetchone()[0])

    def test_report_for_a_cancelled_task_is_rejected(self):
        t = self.submit()
        lease = self.k.lease_next("worker-1")
        self.k.cancel(t)
        self.assert_rejected_and_unchanged(t, lease.epoch, "attempt_not_active")
        self.assertEqual(self.state(t), "cancelled")

    def test_never_issued_epoch_is_rejected(self):
        t = self.submit()
        self.k.lease_next("worker-1")
        self.assert_rejected_and_unchanged(t, 7, "stale_epoch")
