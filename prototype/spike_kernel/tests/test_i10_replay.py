"""I10. Event-sourcing consistency (also asserted in tearDown of every other test)."""
import sqlite3

from relay_kernel import ReplayError, rebuild_from_events, snapshot_tasks
from tests.helpers import KernelCase, body, events


class TestI10Replay(KernelCase):
    def busy_scenario(self):
        verdicts = iter([{"verdict": "fail", "findings": ["redo"]}] + [{"verdict": "pass"}] * 20)
        self.ver.review_fn = lambda inp: next(verdicts)
        self.exe.fn = lambda work: ({"proposed": [{"key": "kid", "goal": "kid"}],
                                     "criteria": work["criteria"] + [{"id": "c9", "text": "extra"}]}
                                    if work["goal"] == "root" else {})
        root = self.submit(ext="root", goal="root")
        up = self.submit(ext="up", goal="up")
        down = self.k.submit("owner", "down", body(goal="down", depends_on=[up]))
        gated = self.submit(ext="gated", goal="gated", project="beta")
        doomed = self.submit(ext="doomed", goal="doomed", project="beta")
        self.k.open_decision("ok?", {"yes": "proceed", "no": "cancel"}, blocks=[gated])
        self.k.cancel(doomed)
        self.k.lease_next("worker-1")
        self.crash()
        self.clock.advance(10_000)
        self.k.tick()
        self.k.run_until_idle()
        self.k.amend_criteria(gated, "owner", [])
        return root, up, down, gated, doomed

    def test_replay_reconstructs_exactly_the_table_state(self):
        root, up, down, gated, doomed = self.busy_scenario()
        rebuilt = rebuild_from_events(self.k.db)
        self.assertEqual(rebuilt, snapshot_tasks(self.k.db))
        self.assertEqual({t: rebuilt[t]["state"] for t in (root, up, down, gated, doomed)},
                         {root: "verified", up: "verified", down: "verified",
                          gated: "waiting_decision", doomed: "cancelled"})
        self.assertEqual(len(rebuilt), 6)  # five submitted + one proposed child
        self.assertEqual(rebuilt[root]["revision_count"], 1)
        self.assertEqual(rebuilt[root]["attempt_count"], 3)  # crashed lease + draft + revision
        self.assertEqual(len(rebuilt[root]["criteria"]), 3)
        self.assertEqual(rebuilt[gated]["criteria"], [])

    def test_replay_works_from_a_cold_connection_with_only_the_events_table(self):
        self.busy_scenario()
        expected = snapshot_tasks(self.k.db)
        cold = sqlite3.connect(":memory:")
        cold.row_factory = sqlite3.Row
        cold.execute("CREATE TABLE events(seq INTEGER PRIMARY KEY, ts REAL, actor TEXT, type TEXT, task_id TEXT, payload TEXT)")
        cold.executemany("INSERT INTO events VALUES(?,?,?,?,?,?)",
                         [tuple(r) for r in self.k.db.execute("SELECT seq, ts, actor, type, task_id, payload FROM events")])
        self.assertEqual(rebuild_from_events(cold), expected)
        cold.close()

    def test_replay_detects_a_table_change_made_without_an_event(self):
        root, *_ = self.busy_scenario()
        self.k.db.execute("UPDATE tasks SET priority = priority + 1 WHERE id=?", (root,))
        self.assertNotEqual(rebuild_from_events(self.k.db), snapshot_tasks(self.k.db))
        self.k.db.execute("UPDATE tasks SET priority = priority - 1 WHERE id=?", (root,))  # restore for tearDown

    def test_event_log_is_append_only(self):
        self.busy_scenario()
        n = len(events(self.k.db))
        with self.assertRaises(sqlite3.IntegrityError):
            self.k.db.execute("UPDATE events SET type='task.created' WHERE seq=1")
        with self.assertRaises(sqlite3.IntegrityError):
            self.k.db.execute("DELETE FROM events WHERE seq=1")
        self.assertEqual(len(events(self.k.db)), n)
        seqs = [e["seq"] for e in events(self.k.db)]
        self.assertEqual(seqs, list(range(1, n + 1)))  # dense, gap-free sequence

    def test_replay_refuses_a_log_containing_an_illegal_transition(self):
        t = self.submit()
        self.k.run_until_idle()
        forged = sqlite3.connect(":memory:")
        forged.row_factory = sqlite3.Row
        forged.execute("CREATE TABLE events(seq INTEGER PRIMARY KEY, ts REAL, actor TEXT, type TEXT, task_id TEXT, payload TEXT)")
        rows = [tuple(r) for r in self.k.db.execute("SELECT seq, ts, actor, type, task_id, payload FROM events")]
        rows.append((len(rows) + 1, 0.0, "mallory", "task.transition", t,
                     '{"from":"verified","to":"ready","reason":null}'))
        forged.executemany("INSERT INTO events VALUES(?,?,?,?,?,?)", rows)
        with self.assertRaises(ReplayError):
            rebuild_from_events(forged)
        forged.close()

    def test_every_state_change_has_its_event_in_the_same_transaction(self):
        """A guard that fires late in a transaction must leave neither state nor state-events behind."""
        t = self.submit()
        self.lease_and_report()
        n_transitions = len(events(self.k.db, "task.transition"))
        with self.assertRaises(Exception):
            with self.k._tx():
                self.k._transition(t, "cancelled", "test", "half-done")  # state + event written...
                raise RuntimeError("crash before COMMIT")                 # ...then the transaction dies
        self.assertEqual(self.state(t), "verifying")
        self.assertEqual(len(events(self.k.db, "task.transition")), n_transitions)
