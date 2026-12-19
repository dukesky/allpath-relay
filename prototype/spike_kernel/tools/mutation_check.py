"""Mutation check: break one guard at a time in a throw-away COPY of the spike and confirm that
the test suite goes red. A mutant that survives means the tests do not really pin that guard.

    /usr/local/bin/python3.12 tools/mutation_check.py      # from the spike directory, ~2-3 minutes

Each mutant is (name, [(file, exact old text, new text), ...]); the old text must occur exactly once.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
K, S = "relay_kernel/kernel.py", "relay_kernel/schema.py"
M = [
 ("I1 reviewer independence dropped (gate + trigger)", [
   (K, 'if latest("review", a["executor"]) != "pass":', 'if latest("review", "") != "pass":'),
   (S, "AND c.kind = 'review' AND c.verdict = 'pass' AND c.actor <> a.executor))", "AND c.kind = 'review' AND c.verdict = 'pass'))")]),
 ("I1 checks for any artifact hash count (gate + trigger)", [
   (K, '"SELECT verdict FROM checks WHERE task_id=? AND artifact_hash=? AND criteria_hash=? AND kind=? "', '"SELECT verdict FROM checks WHERE task_id=? AND ? IS NOT NULL AND ? IS NOT NULL AND kind=? "'),
   (S, "WHERE c.task_id = NEW.id AND c.artifact_hash = NEW.artifact_hash\n              AND c.kind = 'deterministic'", "WHERE c.task_id = NEW.id\n              AND c.kind = 'deterministic'"),
   (S, "WHERE c.task_id = NEW.id AND c.artifact_hash = NEW.artifact_hash\n              AND c.kind = 'review'", "WHERE c.task_id = NEW.id\n              AND c.kind = 'review'")]),
 ("I1 conclude ignores the gate (transition guard must still catch it)", [
   (K, "            if not gaps:\n                self._transition(task_id, \"verified\", actor)", "            if True:\n                self._transition(task_id, \"verified\", actor)")]),
 ("I1 reviewer is shown the self-assessment", [
   (K, '"acceptance_criteria": t["criteria"], "artifact": artifact})', '"acceptance_criteria": t["criteria"], "artifact": artifact, "self_assessment": a["self_assessment"]})')]),
 ("I1 reviewer is shown the previous findings", [
   (K, '"acceptance_criteria": t["criteria"], "artifact": artifact})', '"acceptance_criteria": t["criteria"], "artifact": artifact, "previous": t["findings"]})')]),
 ("I2 any pending decision blocks every task", [
   (K, '"WHERE b.task_id=? AND d.status=\'pending\'", (t["id"],)):', '"WHERE ? IS NOT NULL AND d.status=\'pending\'", (t["id"],)):')]),
 ("I2 deadline resolves to the recommendation instead of the default", [
   (K, 'self._resolve_decision(d["id"], d["default_action"], "defaulted", "kernel")', 'self._resolve_decision(d["id"], d["recommendation"] or d["default_action"], "defaulted", "kernel")')]),
 ("I2 keep_waiting defaults are resolved at the deadline (to the recommendation)", [
   (K, '"AND deadline <= ? AND default_action <> ?", (now, KEEP_WAITING)):', '"AND deadline <= ? AND ? IS NOT NULL", (now, KEEP_WAITING)):'),
   (K, 'self._resolve_decision(d["id"], d["default_action"], "defaulted", "kernel")', 'self._resolve_decision(d["id"], d["recommendation"], "defaulted", "kernel")')]),
 ("I3 expired leases are never swept", [
   (K, "\"SELECT * FROM attempts WHERE status='leased' AND lease_expires <= ?\", (now,)", "\"SELECT * FROM attempts WHERE status='leased' AND lease_expires <= ? AND 0\", (now,)")]),
 ("I3 attempts are unbounded", [
   (K, 'if t["attempt_count"] >= self.config.max_attempts:\n            return "failed", "attempts_exhausted"', 'if False:\n            return "failed", "attempts_exhausted"'),
   (K, "(self.config.max_attempts,))\n            if row is None:", "(10 ** 9,))\n            if row is None:")]),
 ("I4 epoch is not compared", [
   (K, 'if a is None or epoch != t["epoch"]:', 'if a is None:')]),
 ("I4 lease expiry is not checked on report", [
   (K, 'elif self.clock.now() >= a["lease_expires"]:', 'elif False:')]),
 ("I4 refusal does not roll back (commit instead)", [
   (K, '            self.db.execute("ROLLBACK")\n            if isinstance(exc, Rejected):', '            self.db.execute("COMMIT")\n            if isinstance(exc, Rejected):')]),
 ("I5 different body silently returns the original", [
   (K, 'if seen["body_hash"] == h:', 'if True:')]),
 ("I5 no dedupe lookup (always create)", [
   (K, '        if seen:\n            if seen["body_hash"] == h:', '        if False:\n            if seen["body_hash"] == h:')]),
 ("I6 cycle check removed", [(K, "            if cur == task_id:\n                refuse(\"cycle\")", "            if False:\n                refuse(\"cycle\")")]),
 ("I6 self-dependency check removed (python guard only)", [(K, "        if task_id == upstream_id:\n            refuse(\"self_dependency\")", "        if False:\n            refuse(\"self_dependency\")")]),
 ("I6 cancelled upstream not treated specially", [(K, 'if "cancelled" in ups:', 'if False:')]),
 ("I6 ready when ANY upstream verified", [(K, 'if any(s != "verified" for s in ups):', 'if ups and all(s != "verified" for s in ups):')]),
 ("I6 terminal transitions do not re-park dependants", [(K, "        if to in TERMINAL:\n            for (dependant,)", "        if False:\n            for (dependant,)")]),
 ("I7 same-fingerprint escalation removed", [(K, 'outcome = "escalate" if fingerprint == t["last_fingerprint"] else "revise"', 'outcome = "revise"')]),
 ("I7 revision limit removed", [(K, 'if t["revision_count"] >= self.config.max_revisions:', 'if False:')]),
 ("I7 settle is not once-only", [(K, '"UPDATE attempts SET settled=1 WHERE id=? AND settled=0"', '"UPDATE attempts SET settled=1 WHERE id=?"')]),
 ("I7 lease ignores remaining budget", [(K, '"AND b.limit_units - b.reserved - b.spent >= 1 ORDER BY', '"AND 1 ORDER BY')]),
 ("I8 scope containment removed", [(K, "if not scope <= allowed:", "if False:")]),
 ("I8 project inheritance not enforced", [
   (K, 'if p.get("project", parent["project"]) != parent["project"]:', 'if False:'),
   (K, '{**p, "project": parent["project"], "data_scope": sorted(scope)}', '{"project": parent["project"], **p, "data_scope": sorted(scope)}')]),
 ("I8 reconcile also promotes proposed tasks", [(K, 'if self._task(task_id)["state"] in RESTING:', 'if self._task(task_id)["state"] in RESTING | {"proposed"}:')]),
 ("I8 anyone may approve", [(K, '            if principal != OWNER:\n                raise NotAuthorized("only the owner approves', '            if False:\n                raise NotAuthorized("only the owner approves')]),
 ("I8 untrusted submissions are auto-approved", [(K, "if parent is None and principal in self.config.trusted_principals:", "if parent is None:")]),
 ("I9 ratchet removed", [(K, "if violations and principal != OWNER:", "if False:")]),
 ("I9 any principal may amend any task", [(K, '            if principal != OWNER:\n                a = self._attempt(task_id, t["epoch"])', '            if False:\n                a = self._attempt(task_id, t["epoch"])')]),
 ("I10 criteria change written without its event", [(K, "        self._event(principal, event, t[\"id\"], payload)", "        pass")]),
 ("I10 attempt counter bumped without being derivable (extra increment)", [(K, '"UPDATE tasks SET epoch=?, attempt_count = attempt_count + 1 WHERE id=?"', '"UPDATE tasks SET epoch=?, attempt_count = attempt_count + 1, priority = priority + 1 WHERE id=?"')]),
 ("I10 events table loses append-only triggers", [(S, "BEGIN SELECT RAISE(ABORT, 'events are append-only'); END;\nCREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events\nBEGIN SELECT RAISE(ABORT, 'events are append-only'); END;", "BEGIN SELECT 1; END;\nCREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events\nBEGIN SELECT 1; END;")]),
 ("I1 earliest check wins instead of latest", [(K, '"AND actor <> ? ORDER BY id DESC LIMIT 1"', '"AND actor <> ? ORDER BY id ASC LIMIT 1"')]),
 ("I1/I9 evidence not bound to the criteria it was checked against", [(K, "AND artifact_hash=? AND criteria_hash=? AND kind=? \"", "AND artifact_hash=? AND ? IS NOT NULL AND kind=? \"")]),
 ("I2 non-owner may answer a decision", [(K, '            if principal != OWNER:\n                raise NotAuthorized("only the owner answers', '            if False:\n                raise NotAuthorized("only the owner answers')]),
 ("I3 task is not re-parked after its lease is abandoned", [(K, "        if rest:\n            self._rest(attempt", "        if False:\n            self._rest(attempt")]),
 ("I6 dependencies may be added to running tasks", [(K, '        if self._task(task_id)["state"] not in RESTING | {"proposed"}:', '        if False:')]),
 ("I8 child may run before its proposing artifact is verified", [(K, '            self._add_dep(tid, parent["id"], executor)\n', '            pass\n')]),
 ("I10 replay does not validate transitions", [("relay_kernel/replay.py", 'if t["state"] != p["from"] or p["to"] not in TRANSITIONS[p["from"]]:', 'if False:')]),
 ("I10 replay ignores criteria.replaced", [("relay_kernel/replay.py", '    "criteria.replaced": lambda t, p, seq: t.update(criteria=p["criteria"]),\n', '')]),
]

def main() -> int:
    survivors = 0
    for name, edits in M:
        with tempfile.TemporaryDirectory() as tmp:
            dst = os.path.join(tmp, "spike")
            os.makedirs(dst)
            for sub in ("relay_kernel", "tests"):
                shutil.copytree(os.path.join(SRC, sub), os.path.join(dst, sub),
                                ignore=shutil.ignore_patterns("__pycache__"))
            for rel, old, new in edits:
                path = os.path.join(dst, rel)
                text = open(path).read()
                assert text.count(old) == 1, f"mutant {name!r}: anchor not found exactly once in {rel}"
                open(path, "w").write(text.replace(old, new))
            run = subprocess.run([sys.executable, "-m", "unittest", "discover"], cwd=dst,
                                 capture_output=True, text=True)
            red = re.findall(r"^(?:FAIL|ERROR): \S+ \((\S+)\)", run.stderr, re.M)
            classes = sorted({r.split(".")[2] for r in red if r.count(".") >= 2})
            survivors += run.returncode == 0
            print(f"{'KILLED  ' if run.returncode else 'SURVIVED'} | {name} | {len(red)} red | {', '.join(classes)}",
                  flush=True)
    print(f"survivors: {survivors} of {len(M)}")
    return 1 if survivors else 0


if __name__ == "__main__":
    sys.exit(main())
