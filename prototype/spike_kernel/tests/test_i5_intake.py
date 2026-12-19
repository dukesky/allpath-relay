"""I5. Idempotent intake."""
from relay_kernel import IntakeConflict
from tests.helpers import KernelCase, body, dump_state, events


class TestI5IdempotentIntake(KernelCase):
    def test_same_submission_twice_returns_the_same_task_and_one_intake_event(self):
        first = self.k.submit("owner", "msg-42", body(goal="do the thing"))
        before = dump_state(self.k.db)
        n_events = len(events(self.k.db))
        second = self.k.submit("owner", "msg-42", body(goal="do the thing"))
        self.assertEqual(first, second)
        self.assertEqual(dump_state(self.k.db), before)
        self.assertEqual(len(events(self.k.db)), n_events)
        self.assertEqual(len(events(self.k.db, "intake.accepted")), 1)
        self.assertEqual(self.k.db.execute("SELECT COUNT(*) FROM tasks").fetchone()[0], 1)

    def test_body_equality_is_structural_not_textual(self):
        b1 = {"project": "alpha", "goal": "g", "criteria": ["c"], "data_scope": ["notes"]}
        b2 = {"data_scope": ["notes"], "criteria": ["c"], "goal": "g", "project": "alpha"}
        self.assertEqual(self.k.submit("owner", "m", b1), self.k.submit("owner", "m", b2))

    def test_same_key_with_a_different_body_is_a_conflict_that_preserves_the_original(self):
        first = self.k.submit("owner", "msg-42", body(goal="original goal"))
        before = dump_state(self.k.db)
        with self.assertRaises(IntakeConflict):
            self.k.submit("owner", "msg-42", body(goal="a different goal"))
        self.assertEqual(dump_state(self.k.db), before)
        self.assertEqual(self.k.task(first)["goal"], "original goal")
        self.assertEqual(len(events(self.k.db, "intake.accepted")), 1)
        conflict = events(self.k.db, "intake.conflict")
        self.assertEqual(len(conflict), 1)
        self.assertEqual(conflict[0]["task_id"], first)
        # the original is still retrievable idempotently afterwards
        self.assertEqual(self.k.submit("owner", "msg-42", body(goal="original goal")), first)

    def test_idempotency_key_is_scoped_to_the_principal(self):
        a = self.k.submit("owner", "msg-42", body(goal="one"))
        b = self.k.submit("someone-else", "msg-42", body(goal="two"))
        self.assertNotEqual(a, b)
        self.assertEqual(len(events(self.k.db, "intake.accepted")), 2)

    def test_idempotent_after_the_task_has_progressed(self):
        first = self.k.submit("owner", "msg-42", body())
        self.k.run_until_idle()
        self.assertEqual(self.k.submit("owner", "msg-42", body()), first)
        self.assertEqual(self.state(first), "verified")
        self.assertEqual(len(self.exe.calls), 1)
