"""The single-writer control plane.

Rules of the house:
  * Every public mutator runs inside one `_tx()` (BEGIN IMMEDIATE ... COMMIT). Each state change
    writes its event through `_event()` inside that same transaction (I10).
  * `_transition()` is the only code that writes `tasks.state`.
  * A guard says no by raising `Rejected`: the transaction is rolled back, then the refusal is
    appended to the event log on its own, so "rejected and logged" never leaves half-applied state.
  * Executor and verifier are plain callables and are always called OUTSIDE a transaction.
    The approval policy is the exception: it must be a pure function and runs inside one.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from typing import Callable, Optional

from .digest import build_digest
from .model import (DECISION_ACTIONS, KEEP_WAITING, OWNER, RESTING, TERMINAL, TRANSITIONS, Config,
                    DependencyError, EvidenceGateError, IllegalTransition, IntakeConflict, KernelError, Lease,
                    NotAuthorized, RatchetViolation, Rejected, ScopeViolation, StaleResult, SystemClock,
                    Verifier, canonical, digest, sha, task_view)
from .schema import SCHEMA


class Kernel:
    def __init__(self, path: str, clock=None, executor: Optional[Callable[[dict], dict]] = None,
                 verifier: Optional[Verifier] = None, policy: Optional[Callable[[dict, dict], bool]] = None,
                 config: Optional[Config] = None, executor_id: str = "executor"):
        self.clock = clock or SystemClock()
        self.executor, self.verifier, self.policy = executor, verifier, policy
        self.config = config or Config()
        self.executor_id = executor_id
        self.db = sqlite3.connect(path, isolation_level=None)  # autocommit; we issue BEGIN ourselves
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript(SCHEMA)
        self._depth = 0

    def close(self) -> None:
        self.db.close()

    # ------------------------------------------------------------------ plumbing
    @contextmanager
    def _tx(self):
        """One write transaction (re-entrant). State and its events commit together or not at all
        (I10). A `Rejected` guard rolls everything back and is then logged by itself."""
        if self._depth:
            yield
            return
        self.db.execute("BEGIN IMMEDIATE")
        self._depth = 1
        try:
            yield
            self.db.execute("COMMIT")
        except BaseException as exc:
            self.db.execute("ROLLBACK")
            if isinstance(exc, Rejected):
                self.db.execute("BEGIN IMMEDIATE")
                self._event(exc.actor, exc.event, exc.task_id, {"error": str(exc), **exc.payload})
                self.db.execute("COMMIT")
            raise
        finally:
            self._depth = 0

    def _event(self, actor: str, type_: str, task_id: Optional[str] = None, payload: Optional[dict] = None) -> None:
        self.db.execute("INSERT INTO events(ts, actor, type, task_id, payload) VALUES(?,?,?,?,?)",
                        (self.clock.now(), actor, type_, task_id, canonical(payload or {})))

    def _soft(self, fn, *args):
        """Run one optional part of an accepted result (a proposal, a criteria edit). If its guard
        refuses, undo just that part, log the refusal, and let the rest of the result stand (I8, I9)."""
        self.db.execute("SAVEPOINT part")
        try:
            out = fn(*args)
        except Rejected as exc:
            self.db.execute("ROLLBACK TO part")
            self._event(exc.actor, exc.event, exc.task_id, {"error": str(exc), **exc.payload})
            out = None
        self.db.execute("RELEASE part")
        return out

    def _one(self, sql: str, args: tuple = ()):
        return self.db.execute(sql, args).fetchone()

    def _all(self, sql: str, args: tuple = ()):
        return self.db.execute(sql, args).fetchall()

    def _task(self, task_id: str) -> sqlite3.Row:
        row = self._one("SELECT * FROM tasks WHERE id=?", (task_id,))
        if row is None:
            raise KernelError(f"unknown task {task_id!r}")
        return row

    def _attempt(self, task_id: str, epoch: int):
        return self._one("SELECT * FROM attempts WHERE task_id=? AND epoch=?", (task_id, epoch))

    # ------------------------------------------------------------------ read API
    def task(self, task_id: str) -> dict:
        return task_view(self._task(task_id))

    def decision(self, decision_id: int) -> dict:
        row = self._one("SELECT * FROM decisions WHERE id=?", (decision_id,))
        if row is None:
            raise KernelError(f"unknown decision {decision_id!r}")
        blocks = [r[0] for r in self._all(
            "SELECT b.task_id FROM decision_blocks b JOIN tasks t ON t.id=b.task_id "
            "WHERE b.decision_id=? ORDER BY t.seq", (decision_id,))]
        return {**dict(row), "options": json.loads(row["options"]), "blocks": blocks}

    def pending_decisions(self) -> list[dict]:
        return [self.decision(r[0]) for r in self._all("SELECT id FROM decisions WHERE status='pending' ORDER BY id")]

    def budget(self, project: str) -> dict:
        row = self._one("SELECT limit_units, reserved, spent FROM budgets WHERE project=?", (project,))
        return dict(row) if row else {"limit_units": 0, "reserved": 0, "spent": 0}

    # ------------------------------------------------------------------ state machine
    def _transition(self, task_id: str, to: str, actor: str, reason: Optional[str] = None) -> None:
        """The only writer of tasks.state. Enforces the transition table; refuses `verified`
        without current evidence (I1); a terminal state re-parks direct dependants (I6)."""
        t = self._task(task_id)
        if to not in TRANSITIONS[t["state"]]:
            raise IllegalTransition(f"{task_id}: {t['state']} -> {to} is not a legal transition")
        if to == "verified" and (gaps := self.evidence_gaps(task_id)):
            raise EvidenceGateError(f"{task_id} cannot be verified: {gaps}", "verification.refused",
                                    actor, task_id, gaps=gaps)
        self.db.execute("UPDATE tasks SET state=?, reason=? WHERE id=?", (to, reason, task_id))
        self._event(actor, "task.transition", task_id, {"from": t["state"], "to": to, "reason": reason})
        if to in TERMINAL:
            for (dependant,) in self._all("SELECT task_id FROM deps WHERE upstream_id=?", (task_id,)):
                self._reconcile(dependant, actor)

    def _resting_target(self, t: sqlite3.Row) -> tuple[str, Optional[str]]:
        """Where a task that is not being worked on belongs. A pure function of recorded facts:
        attempts used (I3), upstream states (I6), decisions that name THIS task (I2), findings (I7)."""
        if t["attempt_count"] >= self.config.max_attempts:
            return "failed", "attempts_exhausted"
        ups = [r[0] for r in self._all(
            "SELECT u.state FROM deps d JOIN tasks u ON u.id=d.upstream_id WHERE d.task_id=?", (t["id"],))]
        if "cancelled" in ups:
            return "blocked", "upstream_cancelled"   # I6: never a success state
        if "failed" in ups:
            return "blocked", "upstream_failed"
        if self._one("SELECT 1 FROM decision_blocks b JOIN decisions d ON d.id=b.decision_id "
                     "WHERE b.task_id=? AND d.status='pending'", (t["id"],)):
            return "waiting_decision", None          # I2: only tasks named by the decision wait
        if any(s != "verified" for s in ups):
            return "blocked", "upstream_pending"     # I6: ready only when ALL upstreams are verified
        return ("revising" if t["findings"] is not None else "ready"), None

    def _rest(self, task_id: str, actor: str) -> None:
        """Park a task that is leaving `proposed`, `running` or `verifying`."""
        t = self._task(task_id)
        target = self._resting_target(t)
        if (t["state"], t["reason"]) != target:
            self._transition(task_id, target[0], actor, target[1])

    def _reconcile(self, task_id: str, actor: str) -> None:
        """Re-park a task after its facts changed. Only resting tasks move: `proposed` tasks are
        untouched (I8) and so are active and terminal ones."""
        if self._task(task_id)["state"] in RESTING:
            self._rest(task_id, actor)

    # ------------------------------------------------------------------ intake (I5) and approval (I8)
    def submit(self, principal: str, external_id: str, body: dict) -> str:
        """I5: (principal, external_id) is an idempotency key. Same body -> same task and no new
        event; different body -> IntakeConflict and the original is left untouched."""
        with self._tx():
            return self._intake(principal, external_id, body, parent=None)

    def _intake(self, principal: str, external_id: str, body: dict, parent: Optional[sqlite3.Row]) -> str:
        h = digest(body)
        seen = self._one("SELECT * FROM intake WHERE principal=? AND external_id=?", (principal, external_id))
        if seen:
            if seen["body_hash"] == h:
                return seen["task_id"]
            raise IntakeConflict(f"{external_id!r} was already submitted with a different body", "intake.conflict",
                                 principal, seen["task_id"], external_id=external_id,
                                 original_hash=seen["body_hash"], offered_hash=h)
        ups = []
        for up in body.get("depends_on", []):   # a proposal may name a sibling by its key
            sib = parent and self._one("SELECT task_id FROM intake WHERE principal=? AND external_id=?",
                                       (principal, f"{parent['id']}/{up}"))
            ups.append(sib["task_id"] if sib else up)
            if not self._one("SELECT 1 FROM tasks WHERE id=?", (ups[-1],)):
                raise DependencyError(f"unknown upstream {up!r}", "dependency.rejected", principal, None,
                                      external_id=external_id, upstream=up)
        seq = self._one("SELECT COALESCE(MAX(seq), 0) + 1 FROM tasks")[0]
        tid = f"t{seq}"
        fields = {
            "project": body["project"], "goal": body["goal"], "priority": int(body.get("priority", 0)),
            "criteria": [{"id": f"c{i}", "text": c} if isinstance(c, str) else {"id": c["id"], "text": c["text"]}
                         for i, c in enumerate(body.get("criteria", []), start=1)],
            "parent_id": parent["id"] if parent else None,
            "data_scope": sorted(set(body.get("data_scope", []))),
        }
        # I8: every task is born `proposed`; only _approve() moves it on.
        self.db.execute(
            "INSERT INTO tasks(seq, id, project, goal, criteria, state, priority, parent_id, data_scope) "
            "VALUES(?,?,?,?,?,'proposed',?,?,?)",
            (seq, tid, fields["project"], fields["goal"], canonical(fields["criteria"]), fields["priority"],
             fields["parent_id"], canonical(fields["data_scope"])))
        self.db.execute("INSERT OR IGNORE INTO budgets(project, limit_units) VALUES(?,?)",
                        (fields["project"], self.config.default_project_budget))
        self.db.execute("INSERT INTO intake VALUES(?,?,?,?)", (principal, external_id, h, tid))
        self._event(principal, "intake.accepted", tid, {"external_id": external_id, "body_hash": h})
        self._event(principal, "task.created", tid, fields)
        for up in ups:
            self._add_dep(tid, up, principal)
        if body.get("decision"):
            self._open_decision(principal, blocks=[tid], **body["decision"])
        if parent is None and principal in self.config.trusted_principals:
            self._approve(tid, principal, "trusted_principal")
        return tid

    def approve(self, task_id: str, principal: str) -> None:
        """I8: human approval. Only `owner` may promote a proposed task."""
        with self._tx():
            if principal != OWNER:
                raise NotAuthorized("only the owner approves proposed work", "approval.rejected", principal, task_id)
            if self._task(task_id)["state"] != "proposed":
                raise KernelError(f"{task_id} is not proposed")
            self._approve(task_id, principal, "human")

    def _approve(self, task_id: str, actor: str, via: str) -> None:
        """I8: the single exit from `proposed` (via 'trusted_principal', 'policy' or 'human')."""
        self._event(actor, "task.approved", task_id, {"via": via})
        self._rest(task_id, actor)

    # ------------------------------------------------------------------ dependencies (I6)
    def add_dependency(self, task_id: str, upstream_id: str, actor: str = OWNER) -> None:
        with self._tx():
            self._add_dep(task_id, upstream_id, actor)

    def _add_dep(self, task_id: str, upstream_id: str, actor: str) -> None:
        """I6: refuse self-dependencies and anything that would close a cycle."""
        def refuse(why: str):
            raise DependencyError(f"{task_id} -> {upstream_id}: {why}", "dependency.rejected", actor, task_id,
                                  upstream=upstream_id, reason=why)
        if task_id == upstream_id:
            refuse("self_dependency")
        if not self._one("SELECT 1 FROM tasks WHERE id=?", (upstream_id,)):
            refuse("unknown_upstream")
        if self._task(task_id)["state"] not in RESTING | {"proposed"}:
            refuse("task_already_active_or_finished")
        stack, seen = [upstream_id], set()
        while stack:   # walk upstream-of-upstream; reaching task_id means the new edge closes a loop
            cur = stack.pop()
            if cur == task_id:
                refuse("cycle")
            if cur not in seen:
                seen.add(cur)
                stack.extend(r[0] for r in self._all("SELECT upstream_id FROM deps WHERE task_id=?", (cur,)))
        if self.db.execute("INSERT OR IGNORE INTO deps VALUES(?,?)", (task_id, upstream_id)).rowcount:
            self._event(actor, "dependency.added", task_id, {"upstream": upstream_id})
        self._reconcile(task_id, actor)

    def cancel(self, task_id: str, actor: str = OWNER, reason: str = "cancelled_by_owner") -> None:
        """I6: cancelling re-parks dependants as blocked/upstream_cancelled (see _resting_target)."""
        with self._tx():
            if self._task(task_id)["state"] in TERMINAL:
                raise KernelError(f"{task_id} is already {self._task(task_id)['state']}")
            self._cancel(task_id, actor, reason)

    def _cancel(self, task_id: str, actor: str, reason: str) -> None:
        live = self._one("SELECT * FROM attempts WHERE task_id=? AND status='leased'", (task_id,))
        if live:
            self._abandon(live, actor, "task_cancelled", rest=False)
        self._transition(task_id, "cancelled", actor, reason)

    # ------------------------------------------------------------------ leases (I3, I4) and budget (I7)
    def lease_next(self, owner: str, executor: Optional[str] = None) -> Optional[Lease]:
        """Lease the best runnable task. I7: one budget unit is reserved before the attempt exists;
        no budget, no lease. I3: tasks that used up max_attempts are never leased again."""
        executor = executor or self.executor_id
        with self._tx():
            row = self._one(
                "SELECT t.* FROM tasks t JOIN budgets b ON b.project = t.project "
                "WHERE t.state IN ('ready','revising') AND t.attempt_count < ? "
                "AND b.limit_units - b.reserved - b.spent >= 1 ORDER BY t.priority DESC, t.seq LIMIT 1",
                (self.config.max_attempts,))
            if row is None:
                return None
            t = task_view(row)
            epoch, expires = t["epoch"] + 1, self.clock.now() + self.config.lease_seconds
            work = {"task_id": t["id"], "project": t["project"], "goal": t["goal"], "criteria": t["criteria"],
                    "data_scope": t["data_scope"], "findings": t["findings"] or [], "attempt": t["attempt_count"] + 1}
            attempt_id = self.db.execute(
                "INSERT INTO attempts(task_id, epoch, executor, lease_owner, lease_expires, input_digest, status) "
                "VALUES(?,?,?,?,?,?,'leased')", (t["id"], epoch, executor, owner, expires, digest(work))).lastrowid
            self.db.execute("UPDATE budgets SET reserved = reserved + 1 WHERE project=?", (t["project"],))
            self.db.execute("UPDATE tasks SET epoch=?, attempt_count = attempt_count + 1 WHERE id=?", (epoch, t["id"]))
            self._event(owner, "attempt.leased", t["id"], {
                "attempt_id": attempt_id, "epoch": epoch, "executor": executor, "expires": expires,
                "input_digest": digest(work), "reserved_units": 1})
            self._transition(t["id"], "running", owner)
            return Lease(attempt_id, t["id"], epoch, owner, executor, expires, work)

    def _settle_budget(self, attempt_id: int, actor: str) -> bool:
        """I7: charge an attempt exactly once. The 0->1 flip of `settled` and the ledger move are in
        one transaction, so a second call (crash recovery, zombie report, double sweep) is a no-op."""
        if not self.db.execute("UPDATE attempts SET settled=1 WHERE id=? AND settled=0", (attempt_id,)).rowcount:
            return False
        project = self._one("SELECT t.project FROM attempts a JOIN tasks t ON t.id=a.task_id WHERE a.id=?",
                            (attempt_id,))[0]
        self.db.execute("UPDATE budgets SET reserved = reserved - 1, spent = spent + 1 WHERE project=?", (project,))
        self._event(actor, "budget.settled", None, {"attempt_id": attempt_id, "project": project, "units": 1})
        return True

    def set_budget(self, project: str, units: int, principal: str = OWNER) -> None:
        with self._tx():
            if principal != OWNER:
                raise NotAuthorized("only the owner sets budgets", "budget.change_rejected", principal, None,
                                    project=project)
            self.db.execute("INSERT INTO budgets(project, limit_units) VALUES(?,?) "
                            "ON CONFLICT(project) DO UPDATE SET limit_units=excluded.limit_units", (project, units))
            self._event(principal, "budget.set", None, {"project": project, "limit_units": units})

    def _abandon(self, attempt: sqlite3.Row, actor: str, why: str, rest: bool = True) -> None:
        """I3: a lease nobody will honour. The attempt is closed and charged; the task is re-parked."""
        self.db.execute("UPDATE attempts SET status='abandoned' WHERE id=?", (attempt["id"],))
        self._event(actor, "attempt.abandoned", attempt["task_id"],
                    {"attempt_id": attempt["id"], "epoch": attempt["epoch"], "reason": why})
        self._settle_budget(attempt["id"], actor)
        if rest:
            self._rest(attempt["task_id"], actor)

    def tick(self) -> None:
        """Time-driven housekeeping. I3: expired leases are abandoned and their tasks retried.
        I2: a pending decision past its deadline resolves to its declared default and to nothing
        else; `keep_waiting` (or no deadline) never resolves."""
        now = self.clock.now()
        with self._tx():
            for a in self._all("SELECT * FROM attempts WHERE status='leased' AND lease_expires <= ?", (now,)):
                self._abandon(a, "kernel", "lease_expired")
            for d in self._all("SELECT * FROM decisions WHERE status='pending' AND deadline IS NOT NULL "
                               "AND deadline <= ? AND default_action <> ?", (now, KEEP_WAITING)):
                self._resolve_decision(d["id"], d["default_action"], "defaulted", "kernel")

    def report_result(self, task_id: str, epoch: int, result: dict) -> None:
        """I4: accept a result only from the current epoch's live, unexpired lease; anything else
        is refused with no state change. The accepted result may carry proposals (I8) and a
        criteria list (I9); each is guarded separately and cannot sink the result itself."""
        with self._tx():
            t = self._task(task_id)
            a = self._attempt(task_id, epoch)
            why = None
            if a is None or epoch != t["epoch"]:
                why = "stale_epoch"
            elif a["status"] != "leased" or t["state"] != "running":
                why = "attempt_not_active"
            elif self.clock.now() >= a["lease_expires"]:
                why = "lease_expired"
            if why:
                raise StaleResult(f"result for {task_id} epoch {epoch} refused: {why}", "result.rejected",
                                  a["executor"] if a else "unknown", task_id, reason=why, epoch=epoch,
                                  current_epoch=t["epoch"])
            h = sha(result["artifact"])
            self.db.execute("INSERT OR IGNORE INTO artifacts VALUES(?,?)", (h, result["artifact"]))
            self.db.execute("UPDATE attempts SET status='reported', artifact_hash=?, self_assessment=? WHERE id=?",
                            (h, result.get("self_assessment"), a["id"]))
            self.db.execute("UPDATE tasks SET artifact_hash=? WHERE id=?", (h, task_id))
            self._event(a["executor"], "attempt.reported", task_id,
                        {"attempt_id": a["id"], "epoch": epoch, "artifact_hash": h})
            self._settle_budget(a["id"], a["executor"])
            if "criteria" in result:
                self._soft(self._amend_criteria, t, a["executor"], result["criteria"])
            for proposal in result.get("proposed", []):
                self._soft(self._propose_child, t, a["executor"], proposal)
            self._transition(task_id, "verifying", a["executor"])

    # ------------------------------------------------------------------ agent proposals (I8), criteria (I9)
    def _propose_child(self, parent: sqlite3.Row, executor: str, p: dict) -> str:
        """I8: a child enters as `proposed`, in the parent's project, with a data scope no broader
        than the parent's. It also depends on the parent, so it cannot run before the artifact
        that proposed it is verified. Promotion is by the injected pure policy or by the owner."""
        allowed = set(json.loads(parent["data_scope"]))
        scope = set(p.get("data_scope", allowed))
        key = f"{parent['id']}/{p.get('key') or digest(p)[:12]}"
        if not scope <= allowed:
            raise ScopeViolation("child scope is broader than its parent's", "proposal.rejected", executor,
                                 parent["id"], key=key, reason="scope_widening", excess=sorted(scope - allowed))
        if p.get("project", parent["project"]) != parent["project"]:
            raise ScopeViolation("child must stay in its parent's project", "proposal.rejected", executor,
                                 parent["id"], key=key, reason="project_mismatch", project=p["project"])
        known = self._one("SELECT 1 FROM intake WHERE principal=? AND external_id=?", (executor, key))
        tid = self._intake(executor, key, {**p, "project": parent["project"], "data_scope": sorted(scope)}, parent)
        if not known:
            self._add_dep(tid, parent["id"], executor)
            if self.policy and self.policy(self.task(tid), task_view(parent)):
                self._approve(tid, "policy", "policy")
        return tid

    def amend_criteria(self, task_id: str, principal: str, criteria: list[dict]) -> None:
        """I9: the owner may change criteria freely; an executor may only add, and only to the task
        it currently holds a lease on."""
        with self._tx():
            t = self._task(task_id)
            if t["state"] in TERMINAL:
                raise KernelError(f"{task_id} is {t['state']}: its criteria are frozen")
            if principal != OWNER:
                a = self._attempt(task_id, t["epoch"])
                if a is None or a["status"] != "leased" or a["executor"] != principal:
                    raise NotAuthorized(f"{principal} does not hold {task_id}", "criteria.change_rejected",
                                        principal, task_id, reason="not_task_executor")
            self._amend_criteria(t, principal, criteria)

    def _amend_criteria(self, t: sqlite3.Row, principal: str, new: list[dict]) -> None:
        """I9 ratchet: every existing criterion must still be present with identical text unless
        the principal is `owner`. Additions are appended; nothing is reordered or rewritten."""
        old = json.loads(t["criteria"])
        old_text = {c["id"]: c["text"] for c in old}
        new_text: dict[str, str] = {}
        clashes = [c["id"] for c in new if new_text.setdefault(str(c["id"]), str(c["text"])) != str(c["text"])]
        violations = [i for i in old_text if new_text.get(i) != old_text[i]] + clashes
        added = [{"id": i, "text": x} for i, x in new_text.items() if i not in old_text]
        if violations and principal != OWNER:
            raise RatchetViolation(f"{principal} may add criteria but not delete or edit them",
                                   "criteria.change_rejected", principal, t["id"], violations=violations)
        if violations:
            final = [{"id": i, "text": x} for i, x in new_text.items()]
            event, payload = "criteria.replaced", {"criteria": final}
        elif added:
            final, event, payload = old + added, "criteria.added", {"added": added}
        else:
            return
        self.db.execute("UPDATE tasks SET criteria=? WHERE id=?", (canonical(final), t["id"]))
        self._event(principal, event, t["id"], payload)

    # ------------------------------------------------------------------ decisions (I2)
    def open_decision(self, question: str, options: dict, blocks: list[str], recommendation: Optional[str] = None,
                      default_action: str = KEEP_WAITING, deadline: Optional[float] = None,
                      actor: str = OWNER) -> int:
        with self._tx():
            return self._open_decision(actor, question, options, blocks, recommendation, default_action, deadline)

    def _open_decision(self, actor: str, question: str, options: dict, blocks: list[str],
                       recommendation: Optional[str] = None, default_action: str = KEEP_WAITING,
                       deadline: Optional[float] = None) -> int:
        """I2: the default is declared up front and must be `keep_waiting` or one of the options;
        options can only release or cancel work, never complete it. Only `blocks` are affected."""
        if default_action != KEEP_WAITING and default_action not in options:
            raise KernelError(f"default_action {default_action!r} is neither keep_waiting nor an option")
        if recommendation is not None and recommendation not in options:
            raise KernelError(f"recommendation {recommendation!r} is not an option")
        if not options or any(action not in DECISION_ACTIONS for action in options.values()):
            raise KernelError(f"every option must map to one of {DECISION_ACTIONS}")
        did = self.db.execute(
            "INSERT INTO decisions(question, options, recommendation, default_action, deadline, status, opened_by) "
            "VALUES(?,?,?,?,?,'pending',?)",
            (question, canonical(options), recommendation, default_action, deadline, actor)).lastrowid
        for tid in blocks:
            self._task(tid)
            self.db.execute("INSERT INTO decision_blocks VALUES(?,?)", (did, tid))
        self._event(actor, "decision.opened", None, {
            "decision_id": did, "question": question, "options": options, "recommendation": recommendation,
            "default_action": default_action, "deadline": deadline, "blocks": list(blocks)})
        for tid in blocks:
            self._reconcile(tid, actor)
        return did

    def answer_decision(self, decision_id: int, option: str, principal: str = OWNER) -> None:
        with self._tx():
            if principal != OWNER:
                raise NotAuthorized("only the owner answers decisions", "decision.answer_rejected", principal,
                                    None, decision_id=decision_id, option=option)
            self._resolve_decision(decision_id, option, "answered", principal)

    def _resolve_decision(self, decision_id: int, option: str, status: str, actor: str) -> None:
        d = self.decision(decision_id)
        if d["status"] != "pending":
            raise KernelError(f"decision {decision_id} is already {d['status']}")
        if option not in d["options"]:
            raise KernelError(f"{option!r} is not an option of decision {decision_id}")
        self.db.execute("UPDATE decisions SET status=?, answer=? WHERE id=?", (status, option, decision_id))
        self._event(actor, f"decision.{status}", None,
                    {"decision_id": decision_id, "answer": option, "action": d["options"][option]})
        for tid in d["blocks"]:
            if self._task(tid)["state"] in TERMINAL:
                continue
            if d["options"][option] == "cancel":
                self._cancel(tid, actor, f"decision_{decision_id}:{option}")
            else:
                self._reconcile(tid, actor)

    # ------------------------------------------------------------------ verification (I1, I7)
    def record_check(self, attempt_id: int, kind: str, actor: str, verdict: str, evidence_ref: str,
                     findings=()) -> int:
        """Attach evidence to the artifact an attempt reported. The artifact hash is taken from the
        attempt, never from the caller, so evidence cannot be re-pointed at another artifact (I1)."""
        with self._tx():
            a = self._one("SELECT * FROM attempts WHERE id=?", (attempt_id,))
            if a is None or a["artifact_hash"] is None:
                raise KernelError("checks attach to an attempt that reported an artifact")
            t = self._task(a["task_id"])
            if t["state"] in TERMINAL:
                raise KernelError(f"{t['id']} is {t['state']}: its evidence is closed")
            row = (attempt_id, t["id"], a["artifact_hash"], sha(t["criteria"]), kind, actor, verdict,
                   evidence_ref, canonical(list(findings)), self.clock.now())
            check_id = self.db.execute(
                "INSERT INTO checks(attempt_id, task_id, artifact_hash, criteria_hash, kind, actor, verdict, "
                "evidence_ref, findings, ts) VALUES(?,?,?,?,?,?,?,?,?,?)", row).lastrowid
            self._event(actor, "check.recorded", t["id"], {
                "check_id": check_id, "attempt_id": attempt_id, "artifact_hash": a["artifact_hash"],
                "kind": kind, "verdict": verdict, "evidence_ref": evidence_ref})
            return check_id

    def evidence_gaps(self, task_id: str) -> list[str]:
        """I1, the gate. Empty list = may be verified. For the CURRENT artifact hash under the
        CURRENT criteria, the latest deterministic check must pass and the latest review by an
        actor other than the attempt's executor must pass. Old hashes and self-reviews are invisible."""
        t = self._task(task_id)
        a = self._attempt(task_id, t["epoch"])
        if a is None or a["status"] != "reported" or a["artifact_hash"] != t["artifact_hash"]:
            return ["no_reported_artifact"]

        def latest(kind: str, not_actor: str) -> Optional[str]:
            row = self._one(
                "SELECT verdict FROM checks WHERE task_id=? AND artifact_hash=? AND criteria_hash=? AND kind=? "
                "AND actor <> ? ORDER BY id DESC LIMIT 1",
                (task_id, t["artifact_hash"], sha(t["criteria"]), kind, not_actor))
            return row[0] if row else None

        gaps = []
        if latest("deterministic", "") != "pass":
            gaps.append("no_passing_deterministic_check")
        if latest("review", a["executor"]) != "pass":
            gaps.append("no_passing_independent_review")
        return gaps

    def conclude_verification(self, task_id: str, actor: str = "kernel") -> str:
        """Decide a `verifying` task from recorded evidence only. I1: verified iff the gate is
        clear. I7: otherwise revise at most max_revisions times; the same failure fingerprint
        twice in a row escalates to a human decision instead of another loop."""
        with self._tx():
            t = self.task(task_id)
            if t["state"] != "verifying":
                raise KernelError(f"{task_id} is {t['state']}, not verifying")
            gaps = self.evidence_gaps(task_id)
            if not gaps:
                self._transition(task_id, "verified", actor)
                return "verified"
            failing = self._all("SELECT findings FROM checks WHERE task_id=? AND artifact_hash=? AND verdict='fail'",
                                (task_id, t["artifact_hash"]))
            findings = sorted({f for row in failing for f in json.loads(row[0])}) or gaps
            fingerprint = digest(findings)
            if t["revision_count"] >= self.config.max_revisions:
                outcome, reason = "fail", "revision_limit"
            elif t["attempt_count"] >= self.config.max_attempts:
                outcome, reason = "fail", "attempts_exhausted"
            else:
                outcome = "escalate" if fingerprint == t["last_fingerprint"] else "revise"
            self.db.execute(
                "UPDATE tasks SET findings=?, last_fingerprint=?, revision_count = revision_count + ? WHERE id=?",
                (canonical(findings), fingerprint, int(outcome != "fail"), task_id))
            self._event(actor, "verification.failed", task_id,
                        {"fingerprint": fingerprint, "findings": findings, "outcome": outcome})
            if outcome == "fail":
                self._transition(task_id, "failed", actor, reason)
            else:
                if outcome == "escalate":
                    self._open_decision("kernel", f"{task_id} failed verification twice with the same findings: "
                                        f"{'; '.join(findings)}. Retry or abandon?",
                                        {"retry": "proceed", "abandon": "cancel"}, [task_id], recommendation="abandon")
                self._rest(task_id, actor)
            return self._task(task_id)["state"]

    def run_verification(self, task_id: str) -> str:
        """Call the injected verifier and conclude. I1: the reviewer receives exactly the goal,
        the acceptance criteria and the artifact: no self-assessment, no earlier verdict."""
        t = self.task(task_id)
        a = self._attempt(task_id, t["epoch"])
        artifact = self._one("SELECT content FROM artifacts WHERE hash=?", (t["artifact_hash"],))[0]
        det = self.verifier.deterministic({"task_id": task_id, "goal": t["goal"], "acceptance_criteria": t["criteria"],
                                           "artifact": artifact, "artifact_hash": t["artifact_hash"]})
        self.record_check(a["id"], "deterministic", self.verifier.checker_id, "pass" if det["passed"] else "fail",
                          det.get("evidence", ""), [] if det["passed"] else det.get("findings", []))
        review = self.verifier.review({"goal": t["goal"], "acceptance_criteria": t["criteria"], "artifact": artifact})
        self.record_check(a["id"], "review", self.verifier.reviewer_id, review["verdict"],
                          review.get("evidence", ""), review.get("findings", []))
        return self.conclude_verification(task_id)

    # ------------------------------------------------------------------ driver and digest
    def step(self, owner: str = "worker") -> Optional[str]:
        """One unit of progress: finish an interrupted verification (crash between report and
        verdict, I3), else lease -> execute -> report -> verify. Returns the task id or None."""
        self.tick()
        stuck = self._one("SELECT id FROM tasks WHERE state='verifying' ORDER BY seq LIMIT 1")
        if stuck:
            self.run_verification(stuck[0])
            return stuck[0]
        lease = self.lease_next(owner)
        if lease is None:
            return None
        self.report_result(lease.task_id, lease.epoch, self.executor(lease.work))
        self.run_verification(lease.task_id)
        return lease.task_id

    def run_until_idle(self, owner: str = "worker", max_steps: int = 1000) -> int:
        steps = 0
        while steps < max_steps and self.step(owner) is not None:
            steps += 1
        return steps

    def queue_digest(self, project: Optional[str] = None) -> dict:
        """Build the owner digest and put it in the outbox (delivery is somebody else's job).
        Identical content is queued once."""
        with self._tx():
            body = build_digest(self.db, project)
            key = digest(body)
            if self.db.execute("INSERT OR IGNORE INTO outbox(created, kind, dedupe_key, body) VALUES(?,?,?,?)",
                               (self.clock.now(), "digest", key, canonical(body))).rowcount:
                self._event("kernel", "digest.queued", None, {"project": project, "dedupe_key": key})
            return body
