"""Digest outbox: separates 'verified with evidence', 'waiting on you' and 'not done'."""
from relay_kernel import render_digest
from tests.helpers import KernelCase, events


class TestDigestOutbox(KernelCase):
    def scenario(self):
        done = self.submit(ext="done", goal="finish me")
        gated = self.submit(ext="gated", goal="ask first")
        dropped = self.submit(ext="dropped", goal="drop me")
        other = self.submit(ext="other", goal="elsewhere", project="beta")
        d = self.k.open_decision("Ask first?", {"yes": "proceed", "no": "cancel"}, blocks=[gated],
                                 recommendation="yes")
        self.k.cancel(dropped)
        self.k.run_until_idle()
        return done, gated, dropped, other, d

    def test_sections_are_disjoint_in_meaning_and_evidence_is_attached(self):
        done, gated, dropped, other, d = self.scenario()
        digest = self.k.queue_digest("alpha")
        self.assertEqual([v["task_id"] for v in digest["verified_with_evidence"]], [done])
        evidence = digest["verified_with_evidence"][0]["evidence"]
        self.assertEqual({(e["kind"], e["verdict"]) for e in evidence},
                         {("deterministic", "pass"), ("review", "pass")})
        self.assertTrue(all(e["evidence_ref"] for e in evidence))
        self.assertEqual([(w["decision_id"], w["blocks"], w["recommendation"], w["default_action"])
                          for w in digest["waiting_on_you"]], [(d, [gated], "yes", "keep_waiting")])
        self.assertEqual({n["task_id"]: n["state"] for n in digest["not_done"]},
                         {gated: "waiting_decision", dropped: "cancelled"})
        self.assertNotIn(other, str(digest))  # other project is out of this digest
        text = render_digest(digest)
        for heading in ("VERIFIED WITH EVIDENCE", "WAITING ON YOU", "NOT DONE"):
            self.assertIn(heading, text)

    def test_digest_is_queued_in_the_outbox_once_per_distinct_content(self):
        self.scenario()
        self.k.queue_digest("alpha")
        self.k.queue_digest("alpha")  # nothing changed -> not queued again
        self.assertEqual(self.k.db.execute("SELECT COUNT(*) FROM outbox").fetchone()[0], 1)
        self.assertEqual(len(events(self.k.db, "digest.queued")), 1)
        self.submit(ext="new", goal="new work")
        self.k.queue_digest("alpha")
        self.assertEqual(self.k.db.execute("SELECT COUNT(*) FROM outbox").fetchone()[0], 2)
