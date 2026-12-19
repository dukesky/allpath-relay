"""Shared vocabulary of the kernel: states, the legal-transition table, errors, clocks, hashing.

Nothing here touches the database. `TRANSITIONS` is used twice on purpose: by the kernel when it
writes a state change, and by the replayer when it re-reads the event log (I10).
"""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from typing import Any, Callable, Optional

OWNER = "owner"                # the one human principal who may approve, answer and loosen criteria
KEEP_WAITING = "keep_waiting"  # a decision default that means "never auto-resolve" (I2)
DECISION_ACTIONS = ("proceed", "cancel")  # what an option may do to blocked tasks; never "verify" (I1)

TERMINAL = frozenset({"verified", "cancelled", "failed"})
RESTING = frozenset({"ready", "revising", "blocked", "waiting_decision"})  # parked, kernel may re-park
LEASABLE = frozenset({"ready", "revising"})

TRANSITIONS: dict[str, frozenset[str]] = {
    # `proposed` has exactly one way forward: an approval (I8). It can never reach `running` directly.
    "proposed": frozenset({"ready", "blocked", "waiting_decision", "cancelled"}),
    "ready": frozenset({"running", "blocked", "waiting_decision", "cancelled", "failed"}),
    "revising": frozenset({"running", "blocked", "waiting_decision", "cancelled", "failed"}),
    "blocked": frozenset({"ready", "revising", "blocked", "waiting_decision", "cancelled", "failed"}),
    "waiting_decision": frozenset({"ready", "revising", "blocked", "cancelled", "failed"}),
    # A lost lease sends `running` back to a resting state; only a reported result reaches `verifying`.
    "running": frozenset({"verifying", "ready", "revising", "waiting_decision", "cancelled", "failed"}),
    # `verified` is reachable from `verifying` only, and only through the evidence gate (I1).
    "verifying": frozenset({"verified", "revising", "waiting_decision", "cancelled", "failed"}),
    "verified": frozenset(), "cancelled": frozenset(), "failed": frozenset(),
}

# Columns of `tasks` that the event log must be able to reconstruct (I10).
TASK_FIELDS = ("project", "goal", "criteria", "state", "reason", "priority", "parent_id", "data_scope",
               "attempt_count", "revision_count", "epoch", "artifact_hash", "findings", "last_fingerprint")
_JSON_FIELDS = ("criteria", "data_scope", "findings")


class KernelError(Exception):
    """Base class: the request was invalid; nothing was changed."""


class IllegalTransition(KernelError):
    """A state change outside TRANSITIONS was attempted (a kernel bug, not a caller error)."""


class ReplayError(KernelError):
    """The event log does not describe a legal history (I10)."""


class Rejected(KernelError):
    """A guard refused the request. All state is rolled back, then the refusal itself is appended
    to the event log as `event` so that refused attempts stay visible to the owner."""

    def __init__(self, message: str, event: str, actor: str, task_id: Optional[str] = None, **payload: Any):
        super().__init__(message)
        self.event, self.actor, self.task_id, self.payload = event, actor, task_id, payload


class EvidenceGateError(Rejected): """I1"""
class NotAuthorized(Rejected): """I2 / I8 / I9: only `owner` may do this"""
class StaleResult(Rejected): """I4"""
class IntakeConflict(Rejected): """I5"""
class DependencyError(Rejected): """I6"""
class ScopeViolation(Rejected): """I8"""
class RatchetViolation(Rejected): """I9"""


class SystemClock:
    def now(self) -> float:
        return time.time()


class FakeClock:
    """Injected in tests and the demo so that lease expiry and deadlines are deterministic."""

    def __init__(self, start: float = 1_000_000.0):
        self._now = float(start)

    def now(self) -> float:
        return self._now

    def advance(self, seconds: float) -> float:
        self._now += seconds
        return self._now


@dataclass(frozen=True)
class Config:
    lease_seconds: float = 300.0
    max_revisions: int = 2          # I7: revisions allowed after the first draft
    max_attempts: int = 5           # I3: hard cap on executor runs per task, crashes included
    default_project_budget: int = 50  # I7: attempt units a project starts with
    trusted_principals: frozenset = frozenset({OWNER})  # whose submissions skip `proposed` (I8)


@dataclass(frozen=True)
class Verifier:
    """The injected verifier: a deterministic checker plus a reviewer with its own identity."""
    deterministic: Callable[[dict], dict]   # -> {"passed": bool, "evidence": str, "findings": [str]}
    review: Callable[[dict], dict]          # -> {"verdict": "pass"|"fail", "evidence": str, "findings": [str]}
    checker_id: str = "checker"
    reviewer_id: str = "reviewer"


@dataclass(frozen=True)
class Lease:
    """What a worker holds. (task_id, epoch) is the fencing token it must present with its result."""
    attempt_id: int
    task_id: str
    epoch: int
    owner: str
    executor: str
    expires: float
    work: dict


def canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def digest(obj: Any) -> str:
    """Content hash of a JSON-able value, independent of key order."""
    return sha(canonical(obj))


def task_view(row: Any) -> dict:
    """A task row as a plain dict with JSON columns decoded."""
    out = {"id": row["id"]}
    for f in TASK_FIELDS:
        out[f] = json.loads(row[f]) if f in _JSON_FIELDS and row[f] is not None else row[f]
    return out
