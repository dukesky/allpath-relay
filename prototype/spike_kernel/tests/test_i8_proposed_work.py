"""I8. Agent-proposed work is contained."""
from relay_kernel import NotAuthorized
from tests.helpers import EXECUTOR_ID, KernelCase, body, events


def proposer(children):
    """Executor behaviour: the root task proposes `children`, everything else just does its work."""
    return lambda work: {"proposed": children} if work["goal"] == "root" else {}


class TestI8ProposedWork(KernelCase):
    def children_of(self, parent):
        return [self.k.task(r[0]) for r in
                self.k.db.execute("SELECT id FROM tasks WHERE parent_id=? ORDER BY seq", (parent,))]

    def test_children_enter_as_proposed_inherit_project_and_do_not_run(self):
        self.exe.fn = proposer([{"key": "a", "goal": "child a", "criteria": ["done"]},
                                {"key": "b", "goal": "child b", "criteria": ["done"], "data_scope": ["notes"]}])
        root = self.submit(goal="root", project="catchup")
        self.k.run_until_idle()
        self.assertEqual(self.state(root), "verified")
        kids = self.children_of(root)
        self.assertEqual([k["goal"] for k in kids], ["child a", "child b"])
        for kid in kids:
            self.assertEqual(kid["state"], "proposed")
            self.assertEqual(kid["project"], "catchup")
            self.assertEqual(kid["parent_id"], root)
        self.assertEqual(kids[0]["data_scope"], ["notes", "papers"])  # omitted -> inherits parent's scope
        self.assertEqual(kids[1]["data_scope"], ["notes"])            # narrower is fine
        self.assertEqual([c["task_id"] for c in self.exe.calls], [root])  # proposed work never ran

    def test_scope_widening_is_rejected_and_logged_without_losing_the_rest(self):
        self.exe.fn = proposer([{"key": "ok", "goal": "stay in scope", "data_scope": ["papers"]},
                                {"key": "wide", "goal": "read everything",
                                 "data_scope": ["notes", "production-logs"]}])
        root = self.submit(goal="root")
        self.k.run_until_idle()
        self.assertEqual(self.state(root), "verified")  # the parent's own result still stands
        self.assertEqual([k["goal"] for k in self.children_of(root)], ["stay in scope"])
        rejected = events(self.k.db, "proposal.rejected", root)
        self.assertEqual(len(rejected), 1)
        self.assertEqual(rejected[0]["actor"], EXECUTOR_ID)
        self.assertEqual(rejected[0]["payload"]["reason"], "scope_widening")
        self.assertEqual(rejected[0]["payload"]["excess"], ["production-logs"])
        self.assertEqual(self.k.db.execute("SELECT COUNT(*) FROM tasks").fetchone()[0], 2)

    def test_child_cannot_be_planted_in_another_project(self):
        self.exe.fn = proposer([{"key": "x", "goal": "sneak into beta", "project": "beta"}])
        root = self.submit(goal="root", project="alpha")
        self.k.run_until_idle()
        self.assertEqual(self.children_of(root), [])
        rejected = events(self.k.db, "proposal.rejected", root)
        self.assertEqual([e["payload"]["reason"] for e in rejected], ["project_mismatch"])

    def test_policy_rule_can_promote_a_proposal(self):
        seen = []

        def policy(child, parent):
            seen.append((child["goal"], parent["id"]))
            return child["goal"].startswith("safe")

        self.k.close()
        self.k = self.open(policy=policy)
        self.exe.fn = proposer([{"key": "s", "goal": "safe child"}, {"key": "r", "goal": "risky child"}])
        root = self.submit(goal="root")
        self.k.run_until_idle()
        safe, risky = self.children_of(root)
        self.assertEqual((safe["state"], risky["state"]), ("verified", "proposed"))
        self.assertEqual(seen, [("safe child", root), ("risky child", root)])
        approvals = events(self.k.db, "task.approved", safe["id"])
        self.assertEqual([(e["actor"], e["payload"]["via"]) for e in approvals], [("policy", "policy")])
        self.assertEqual(events(self.k.db, "task.approved", risky["id"]), [])

    def test_human_approval_promotes_and_agents_cannot_approve(self):
        self.exe.fn = proposer([{"key": "a", "goal": "child a"}])
        root = self.submit(goal="root")
        self.k.run_until_idle()
        kid = self.children_of(root)[0]["id"]
        with self.assertRaises(NotAuthorized):
            self.k.approve(kid, EXECUTOR_ID)
        self.assertEqual(self.state(kid), "proposed")
        self.assertEqual(len(events(self.k.db, "approval.rejected", kid)), 1)
        self.k.approve(kid, "owner")
        self.assertEqual(self.state(kid), "ready")
        self.k.run_until_idle()
        self.assertEqual(self.state(kid), "verified")

    def test_only_approval_events_ever_precede_leaving_proposed(self):
        self.exe.fn = proposer([{"key": "a", "goal": "child a"}])
        root = self.submit(goal="root")
        self.k.run_until_idle()
        kid = self.children_of(root)[0]["id"]
        # Poke at it with everything that reconciles resting tasks: none of it may promote.
        d = self.k.open_decision("irrelevant?", {"go": "proceed"}, blocks=[kid])
        self.k.answer_decision(d, "go")
        other = self.submit(ext="other", goal="other")
        self.k.add_dependency(kid, other)
        self.k.run_until_idle()
        self.clock.advance(10 ** 6)
        self.k.tick()
        self.assertEqual(self.state(kid), "proposed")

    def test_submission_by_an_untrusted_principal_is_only_proposed(self):
        t = self.k.submit("some-agent", "idea-1", body(goal="agent idea"))
        self.assertEqual(self.state(t), "proposed")
        self.k.run_until_idle()
        self.assertEqual(self.exe.calls, [])

    def test_reproposing_the_same_child_across_revisions_is_idempotent(self):
        verdicts = iter([{"verdict": "fail", "findings": ["redo"]}, {"verdict": "pass"}])
        self.ver.review_fn = lambda inp: next(verdicts)
        self.exe.fn = proposer([{"key": "a", "goal": "child a"}])
        root = self.submit(goal="root")
        self.k.run_until_idle()
        self.assertEqual(len(self.exe.calls_for(root)), 2)
        self.assertEqual(len(self.children_of(root)), 1)

    def test_child_waits_for_the_parent_artifact_to_be_verified(self):
        self.ver.review_fn = lambda inp: {"verdict": "fail", "findings": ["bad decomposition"]}
        self.k.close()
        self.k = self.open(policy=lambda child, parent: True)
        self.exe.fn = proposer([{"key": "a", "goal": "child a"}])
        root = self.submit(goal="root")
        self.k.step()
        kid = self.children_of(root)[0]
        self.assertEqual((self.state(root), kid["state"], kid["reason"]),
                         ("revising", "blocked", "upstream_pending"))
        self.k.run_until_idle()
        self.assertEqual(self.exe.calls_for(kid["id"]), [])  # parent never verified -> child never ran
