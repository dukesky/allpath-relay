"""I6. Dependencies: no self/cyclic edges, cancellation blocks dependants, readiness needs all upstreams verified."""
import sqlite3

from relay_kernel import DependencyError
from tests.helpers import KernelCase, body, dump_state, events


class TestI6Dependencies(KernelCase):
    def test_self_dependency_is_rejected(self):
        a = self.submit(ext="a")
        before = dump_state(self.k.db)
        with self.assertRaises(DependencyError):
            self.k.add_dependency(a, a)
        self.assertEqual(dump_state(self.k.db), before)
        rejected = events(self.k.db, "dependency.rejected", a)
        self.assertEqual([e["payload"]["reason"] for e in rejected], ["self_dependency"])
        with self.assertRaises(sqlite3.IntegrityError):  # schema-level backstop
            self.k.db.execute("INSERT INTO deps(task_id, upstream_id) VALUES(?,?)", (a, a))

    def test_cycles_are_rejected_at_registration(self):
        a, b, c = (self.submit(ext=x, goal=x) for x in "abc")
        self.k.add_dependency(b, a)  # b needs a
        self.k.add_dependency(c, b)  # c needs b
        before = dump_state(self.k.db)
        with self.assertRaises(DependencyError):
            self.k.add_dependency(a, b)  # 2-cycle
        with self.assertRaises(DependencyError):
            self.k.add_dependency(a, c)  # 3-cycle
        self.assertEqual(dump_state(self.k.db), before)
        self.assertEqual(self.k.db.execute("SELECT COUNT(*) FROM deps").fetchone()[0], 2)
        reasons = [e["payload"]["reason"] for e in events(self.k.db, "dependency.rejected", a)]
        self.assertEqual(reasons, ["cycle", "cycle"])

    def test_unknown_upstream_is_rejected(self):
        with self.assertRaises(DependencyError):
            self.k.submit("owner", "x", body(depends_on=["t999"]))
        self.assertEqual(self.k.db.execute("SELECT COUNT(*) FROM tasks").fetchone()[0], 0)

    def test_dependant_becomes_ready_only_when_all_upstreams_are_verified(self):
        up1 = self.submit(ext="u1", goal="upstream one", priority=5)
        up2 = self.submit(ext="u2", goal="upstream two")
        down = self.k.submit("owner", "d", body(goal="downstream", depends_on=[up1, up2], priority=99))
        task = self.k.task(down)
        self.assertEqual((task["state"], task["reason"]), ("blocked", "upstream_pending"))

        self.assertEqual(self.k.step(), up1)  # highest-priority *leasable* task; `down` is not leasable
        self.assertEqual(self.state(up1), "verified")
        self.assertEqual(self.state(down), "blocked")  # one of two is not enough

        self.assertEqual(self.k.step(), up2)
        self.assertEqual(self.state(down), "ready")
        self.k.run_until_idle()
        self.assertEqual(self.state(down), "verified")
        self.assertEqual([c["task_id"] for c in self.exe.calls], [up1, up2, down])

    def test_upstream_in_revision_keeps_dependant_blocked(self):
        verdicts = iter([{"verdict": "fail", "findings": ["nope"]}, {"verdict": "pass"}, {"verdict": "pass"}])
        self.ver.review_fn = lambda inp: next(verdicts)
        up = self.submit(ext="u", goal="upstream")
        down = self.k.submit("owner", "d", body(goal="downstream", depends_on=[up]))
        self.k.step()
        self.assertEqual((self.state(up), self.state(down)), ("revising", "blocked"))
        self.k.step()
        self.assertEqual((self.state(up), self.state(down)), ("verified", "ready"))

    def test_cancelling_upstream_blocks_dependants_and_never_completes_them(self):
        up = self.submit(ext="u", goal="upstream")
        other = self.submit(ext="o", goal="other upstream")
        down = self.k.submit("owner", "d", body(goal="downstream", depends_on=[up, other]))
        self.k.cancel(up)
        task = self.k.task(down)
        self.assertEqual((task["state"], task["reason"]), ("blocked", "upstream_cancelled"))
        self.k.run_until_idle()  # `other` verifies; that must not release `down`
        self.assertEqual(self.state(other), "verified")
        task = self.k.task(down)
        self.assertEqual((task["state"], task["reason"]), ("blocked", "upstream_cancelled"))
        self.assertEqual(self.exe.calls_for(down), [])
        seen = {e["payload"]["to"] for e in events(self.k.db, "task.transition", down)}
        self.assertEqual(seen, {"blocked"})  # proposed->blocked, then reason change only

    def test_cancelling_upstream_of_an_already_ready_dependant(self):
        up = self.submit(ext="u", goal="upstream")
        down = self.submit(ext="d", goal="downstream")
        self.assertEqual(self.state(down), "ready")
        self.k.add_dependency(down, up)
        self.assertEqual(self.state(down), "blocked")
        self.k.cancel(up)
        self.assertEqual(self.k.task(down)["reason"], "upstream_cancelled")

    def test_dependencies_cannot_be_added_to_a_running_task(self):
        a = self.submit(ext="a", goal="a")
        b = self.submit(ext="b", goal="b")
        self.k.lease_next("worker-1")
        self.assertEqual(self.state(a), "running")
        with self.assertRaises(DependencyError):
            self.k.add_dependency(a, b)
