"""I1. Evidence-gated completion."""
import json
import sqlite3

from relay_kernel import EvidenceGateError
from tests.helpers import EXECUTOR_ID, REVIEWER_ID, SELF_ASSESSMENT, KernelCase, events

PRIOR_VERDICT = "PRIOR-VERDICT-SENTINEL: the draft lacks a time-based split"


class TestI1EvidenceGate(KernelCase):
    def test_happy_path_verified_carries_both_kinds_of_evidence(self):
        t = self.submit()
        self.k.step()
        task = self.k.task(t)
        self.assertEqual(task["state"], "verified")
        rows = self.k.db.execute(
            "SELECT kind, actor, verdict FROM checks WHERE task_id=? AND artifact_hash=?",
            (t, task["artifact_hash"])).fetchall()
        self.assertEqual({(r["kind"], r["verdict"]) for r in rows},
                         {("deterministic", "pass"), ("review", "pass")})
        self.assertNotIn(EXECUTOR_ID, {r["actor"] for r in rows if r["kind"] == "review"})

    def test_deterministic_check_alone_is_not_enough(self):
        t = self.submit()
        lease = self.lease_and_report()
        self.k.record_check(lease.attempt_id, "deterministic", "checker-ci", "pass", "exit_code=0")
        self.assertEqual(self.k.evidence_gaps(t), ["no_passing_independent_review"])
        self.assertNotEqual(self.k.conclude_verification(t), "verified")
        self.assertEqual(self.state(t), "revising")

    def test_review_alone_is_not_enough(self):
        t = self.submit()
        lease = self.lease_and_report()
        self.k.record_check(lease.attempt_id, "review", REVIEWER_ID, "pass", "review#1")
        self.assertEqual(self.k.evidence_gaps(t), ["no_passing_deterministic_check"])
        self.assertNotEqual(self.k.conclude_verification(t), "verified")

    def test_review_by_the_executor_identity_does_not_count(self):
        t = self.submit()
        lease = self.lease_and_report()
        self.k.record_check(lease.attempt_id, "deterministic", "checker-ci", "pass", "exit_code=0")
        self.k.record_check(lease.attempt_id, "review", EXECUTOR_ID, "pass", "self-review")
        self.assertIn("no_passing_independent_review", self.k.evidence_gaps(t))
        self.assertNotEqual(self.k.conclude_verification(t), "verified")
        # ...and an independent reviewer on the very same artifact does count.
        t2 = self.submit(ext="x2", goal="second", priority=9)
        lease2 = self.lease_and_report()
        self.assertEqual(lease2.task_id, t2)
        self.k.record_check(lease2.attempt_id, "deterministic", "checker-ci", "pass", "exit_code=0")
        self.k.record_check(lease2.attempt_id, "review", REVIEWER_ID, "pass", "review#1")
        self.assertEqual(self.k.conclude_verification(t2), "verified")

    def test_self_reviewing_configuration_never_reaches_verified(self):
        self.k.close()
        self.k = self.open(verifier=self.ver.as_verifier(reviewer_id=EXECUTOR_ID))
        t = self.submit()
        self.k.run_until_idle()
        self.assertNotEqual(self.state(t), "verified")
        self.assertEqual(self.state(t), "waiting_decision")  # same finding twice -> escalated (I7)

    def test_passing_checks_for_an_older_artifact_hash_do_not_count(self):
        t = self.submit()
        first = self.lease_and_report(artifact="draft ONE")
        self.k.record_check(first.attempt_id, "deterministic", "checker-ci", "pass", "exit_code=0")
        self.k.record_check(first.attempt_id, "review", REVIEWER_ID, "fail", "review#1", ["needs more"])
        self.assertEqual(self.k.conclude_verification(t), "revising")

        second = self.lease_and_report(artifact="draft TWO")
        # Late-arriving passes for the OLD artifact, plus only a deterministic pass for the new one.
        self.k.record_check(first.attempt_id, "review", REVIEWER_ID, "pass", "review#late")
        self.k.record_check(second.attempt_id, "deterministic", "checker-ci", "pass", "exit_code=0")
        self.assertEqual(self.k.evidence_gaps(t), ["no_passing_independent_review"])
        with self.assertRaises(EvidenceGateError):
            with self.k._tx():
                self.k._transition(t, "verified", "test")
        self.assertEqual(self.state(t), "verifying")

        self.k.record_check(second.attempt_id, "review", REVIEWER_ID, "pass", "review#2")
        self.assertEqual(self.k.conclude_verification(t), "verified")
        self.assertEqual(len(events(self.k.db, "verification.refused", t)), 1)

    def test_a_later_failing_check_supersedes_an_earlier_pass_on_the_same_artifact(self):
        t = self.submit()
        lease = self.lease_and_report()
        self.k.record_check(lease.attempt_id, "review", REVIEWER_ID, "pass", "review#1")
        self.k.record_check(lease.attempt_id, "deterministic", "checker-ci", "pass", "exit_code=0")
        self.k.record_check(lease.attempt_id, "deterministic", "checker-ci", "fail", "exit_code=1", ["flaky"])
        self.assertEqual(self.k.evidence_gaps(t), ["no_passing_deterministic_check"])

    def test_reviewer_input_has_goal_criteria_artifact_and_nothing_else(self):
        verdicts = iter([{"verdict": "fail", "findings": [PRIOR_VERDICT]}, {"verdict": "pass"}])
        self.ver.review_fn = lambda inp: next(verdicts)
        t = self.submit(goal="plan the experiment")
        self.k.run_until_idle()
        self.assertEqual(self.state(t), "verified")
        self.assertEqual(len(self.ver.review_inputs), 2)
        for i, inp in enumerate(self.ver.review_inputs, start=1):
            self.assertEqual(set(inp), {"goal", "acceptance_criteria", "artifact"})
            self.assertEqual(inp["goal"], "plan the experiment")
            self.assertEqual([c["text"] for c in inp["acceptance_criteria"]],
                             ["is written down", "cites a source"])
            self.assertEqual(inp["artifact"], f"artifact for [plan the experiment] attempt {i}")
            blob = json.dumps(inp)
            self.assertNotIn("SELF-ASSESSMENT-SENTINEL", blob)
            self.assertNotIn("PRIOR-VERDICT-SENTINEL", blob)
        # The self-assessment was really supplied, and the findings really flow to the executor only.
        stored = [r[0] for r in self.k.db.execute("SELECT self_assessment FROM attempts")]
        self.assertEqual(stored, [SELF_ASSESSMENT, SELF_ASSESSMENT])
        self.assertEqual(self.exe.calls[0]["findings"], [])
        self.assertEqual(self.exe.calls[1]["findings"], [PRIOR_VERDICT])

    def test_raw_sql_cannot_mark_a_task_verified_without_evidence(self):
        t = self.submit()
        self.lease_and_report()
        with self.assertRaises(sqlite3.IntegrityError):
            self.k.db.execute("UPDATE tasks SET state='verified' WHERE id=?", (t,))
        self.assertEqual(self.state(t), "verifying")

    def test_verified_is_terminal(self):
        t = self.submit()
        self.k.step()
        with self.assertRaises(sqlite3.IntegrityError):
            self.k.db.execute("UPDATE tasks SET state='ready' WHERE id=?", (t,))
        with self.assertRaises(Exception):
            self.k.cancel(t)
        self.assertEqual(self.state(t), "verified")
