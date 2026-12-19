"""I3. Crash recovery: an abandoned lease expires, the task is retried, attempts are bounded."""
import os
import subprocess
import sys
import textwrap

from relay_kernel import Config
from tests.helpers import KernelCase, events

SPIKE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def attempts(k, task_id):
    return [(r["epoch"], r["status"]) for r in
            k.db.execute("SELECT epoch, status FROM attempts WHERE task_id=? ORDER BY epoch", (task_id,))]


class TestI3CrashRecovery(KernelCase):
    config = Config(lease_seconds=100, max_attempts=3)

    def test_abandoned_lease_expires_and_the_task_is_retried(self):
        t = self.submit()
        lease = self.k.lease_next("worker-1")
        self.assertEqual(self.state(t), "running")
        self.crash()  # process died holding the lease, nothing recorded

        self.clock.advance(99)
        self.k.tick()
        self.assertEqual(self.state(t), "running")  # lease still valid: nobody may steal it
        self.assertIsNone(self.k.lease_next("worker-2"))

        self.clock.advance(1)
        self.k.tick()
        self.assertEqual(attempts(self.k, t), [(lease.epoch, "abandoned")])
        self.assertEqual(self.state(t), "ready")

        self.k.run_until_idle()
        self.assertEqual(self.state(t), "verified")
        self.assertEqual(attempts(self.k, t), [(1, "abandoned"), (2, "reported")])
        self.assertEqual(self.k.task(t)["attempt_count"], 2)

    def test_total_attempts_are_bounded(self):
        t = self.submit()
        leases = 0
        for _ in range(10):
            if self.k.lease_next("worker-1"):
                leases += 1
            self.crash()
            self.clock.advance(101)
            self.k.tick()
        self.assertEqual(leases, 3)
        task = self.k.task(t)
        self.assertEqual((task["state"], task["reason"], task["attempt_count"]),
                         ("failed", "attempts_exhausted", 3))
        self.assertEqual(attempts(self.k, t), [(1, "abandoned"), (2, "abandoned"), (3, "abandoned")])

    def test_crash_between_report_and_verdict_resumes_verification(self):
        t = self.submit()
        self.lease_and_report()
        self.assertEqual(self.state(t), "verifying")
        self.crash()
        self.k.run_until_idle()
        self.assertEqual(self.state(t), "verified")
        self.assertEqual(len(self.exe.calls), 0)  # no re-execution, only re-verification

    def _child(self, code):
        script = textwrap.dedent("""
            import os, sys
            sys.path.insert(0, %r)
            from relay_kernel import Kernel, FakeClock, Config
            k = Kernel(%r, FakeClock(%r), config=Config(lease_seconds=100, max_attempts=3))
        """) % (SPIKE_ROOT, self.path, self.clock.now()) + textwrap.dedent(code)
        return subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=60)

    def test_real_process_kill_while_holding_a_lease(self):
        t = self.submit()
        proc = self._child("""
            lease = k.lease_next("doomed-worker")
            print(lease.task_id, lease.epoch, flush=True)
            os._exit(9)   # hard kill: no atexit, no close, no rollback handlers
        """)
        self.assertEqual(proc.returncode, 9, proc.stderr)
        self.assertEqual(proc.stdout.split(), [t, "1"])
        self.k.close()
        self.k = self.open()
        self.assertEqual(self.state(t), "running")
        self.clock.advance(101)
        self.k.tick()
        self.assertEqual(self.state(t), "ready")
        self.k.run_until_idle()
        self.assertEqual(self.state(t), "verified")
        self.assertEqual(attempts(self.k, t), [(1, "abandoned"), (2, "reported")])

    def test_process_kill_mid_transaction_leaves_no_partial_state(self):
        t = self.submit()
        proc = self._child("""
            real = k._event
            def dying_event(actor, type_, task_id=None, payload=None):
                real(actor, type_, task_id, payload)
                if type_ == "attempt.leased":
                    os._exit(7)   # attempt row + event written, COMMIT never happens
            k._event = dying_event
            k.lease_next("doomed-worker")
        """)
        self.assertEqual(proc.returncode, 7, proc.stderr)
        self.k.close()
        self.k = self.open()
        self.assertEqual(self.state(t), "ready")
        self.assertEqual(attempts(self.k, t), [])
        self.assertEqual(events(self.k.db, "attempt.leased"), [])
        self.assertEqual(self.k.budget("alpha")["reserved"], 0)
        self.k.run_until_idle()
        self.assertEqual(self.state(t), "verified")
