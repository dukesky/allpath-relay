"""relay_kernel: a walking-skeleton task-orchestration kernel (spike).

One SQLite file, one writer, an append-only event log, and guards for invariants I1-I10.
See RESULTS.md for the schema overview, the state diagram and the limitations.
"""
from .digest import build_digest, render_digest
from .kernel import Kernel
from .model import (KEEP_WAITING, OWNER, TRANSITIONS, Config, DependencyError, EvidenceGateError, FakeClock,
                    IllegalTransition, IntakeConflict, KernelError, Lease, NotAuthorized, RatchetViolation,
                    Rejected, ReplayError, ScopeViolation, StaleResult, SystemClock, Verifier)
from .replay import rebuild_from_events, snapshot_tasks

__all__ = [
    "Kernel", "Config", "Verifier", "Lease", "FakeClock", "SystemClock", "KEEP_WAITING", "OWNER", "TRANSITIONS",
    "KernelError", "Rejected", "IllegalTransition", "ReplayError", "EvidenceGateError", "NotAuthorized",
    "StaleResult", "IntakeConflict", "DependencyError", "ScopeViolation", "RatchetViolation",
    "rebuild_from_events", "snapshot_tasks", "build_digest", "render_digest",
]
