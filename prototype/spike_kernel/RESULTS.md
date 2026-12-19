# Spike: task-orchestration kernel (walking skeleton)

A single-writer control plane for background agent work on one SQLite file. It does not run
models: the executor, the verifier (deterministic checker + reviewer) and the approval policy are
injected callables, and the clock is injected so tests control time. Standard library only,
Python 3.12, no network. Independent implementation; nothing was read from other directories.

**Outcome: 76 tests, all passing; 42 of 42 guard mutations detected by the suite.**

## Reproduce

```
cd <repo>/prototype/spike_kernel
/usr/local/bin/python3.12 -m unittest discover -v     # 76 tests, ~3 s
/usr/local/bin/python3.12 demo.py                     # scripted scenario, timeline + digest
/usr/local/bin/python3.12 tools/mutation_check.py     # optional, ~2-3 min: breaks each guard in a copy
```

## Layout

| Path | Lines (code / total) | What |
|---|---|---|
| `relay_kernel/model.py` | 76 / 139 | states, the legal-transition table, errors, clocks, hashing, `Config`, `Verifier`, `Lease` |
| `relay_kernel/schema.py` | 107 / 117 | DDL, plus triggers/constraints that back up I1, I6, I10 below Python |
| `relay_kernel/kernel.py` | 495 / 618 | `Kernel`: every mutator, every guard (docstrings name the invariant) |
| `relay_kernel/replay.py` | 45 / 67 | `rebuild_from_events()` and `snapshot_tasks()` (I10) |
| `relay_kernel/digest.py` | 51 / 66 | owner digest builder and text renderer |
| `tests/` | 14 files | one class per invariant, a digest test, a seeded randomized scenario |
| `demo.py` | | the scripted `catchup` scenario |
| `tools/mutation_check.py` | | evidence that the tests bite (see "Do the tests bite?") |

The package is 786 code lines (1,025 physical lines with docstrings, comments and SQL). That is at
the top of the 500-800 target; the overshoot is docstrings.

## Schema overview

One file, `journal_mode=WAL`, `foreign_keys=ON`. JSON values are stored as canonical TEXT.

| Table | Purpose | Notable columns / constraints |
|---|---|---|
| `tasks` | one row per task | `state` (CHECK on the 10 states), `reason` (why blocked/failed/cancelled), `criteria` JSON `[{id,text}]`, `data_scope` JSON list, `parent_id`, `priority`, `attempt_count`, `revision_count`, `epoch` (fencing counter), `artifact_hash` (the CURRENT artifact), `findings`, `last_fingerprint` |
| `intake` | idempotency ledger (I5) | PK `(principal, external_id)`, `body_hash`, `task_id` |
| `deps` | dependency edges (I6) | PK `(task_id, upstream_id)`, `CHECK (task_id <> upstream_id)` |
| `attempts` | one executor run | `epoch` (UNIQUE per task), `executor` identity, `lease_owner`, `lease_expires`, `input_digest`, `artifact_hash`, `self_assessment`, `status` leased/reported/abandoned, `settled` 0/1; partial unique index: at most one `leased` row per task |
| `artifacts` | content-addressed artifact text | `hash` PK |
| `checks` | evidence (I1) | `attempt_id`, `artifact_hash` (copied from the attempt, never caller-supplied), `criteria_hash`, `kind` deterministic/review, `actor`, `verdict` pass/fail, `evidence_ref`, `findings` |
| `decisions` + `decision_blocks` | human decision queue (I2) | `options` JSON `{option: proceed|cancel}`, `recommendation`, `default_action` (`keep_waiting` or an option), `deadline`, `status` pending/answered/defaulted; the blocks table names exactly which tasks wait |
| `budgets` | attempt units per project (I7) | `limit_units`, `reserved`, `spent`, `CHECK (reserved + spent <= limit_units)` |
| `outbox` | digests waiting for delivery | `dedupe_key` UNIQUE (content hash) |
| `events` | append-only log | `seq`, `ts`, `actor`, `type`, `task_id`, `payload`; UPDATE and DELETE abort by trigger |

Event types that change task rows (and are therefore folded by the replayer): `task.created`,
`task.transition`, `attempt.leased`, `attempt.reported`, `verification.failed`, `criteria.added`,
`criteria.replaced`. Everything else is audit only: `intake.accepted`, `task.approved`,
`dependency.added`, `attempt.abandoned`, `budget.settled`, `budget.set`, `check.recorded`,
`decision.opened/answered/defaulted`, `digest.queued`, and the refusals `intake.conflict`,
`dependency.rejected`, `result.rejected`, `proposal.rejected`, `criteria.change_rejected`,
`approval.rejected`, `decision.answer_rejected`, `verification.refused`, `budget.change_rejected`.

### How a mutation is shaped

Every public mutator runs in one `BEGIN IMMEDIATE ... COMMIT`. State and its events commit together.
A guard refuses by raising `Rejected`: the whole transaction rolls back, then the refusal is appended
as its own event. Optional parts of an accepted result (a proposed child, a criteria edit) run inside
a SAVEPOINT, so one refused part is undone and logged without sinking the result.
`_transition()` is the only code that writes `tasks.state`.

"Parked" states (`ready`, `revising`, `blocked`, `waiting_decision`) are not set ad hoc. One function,
`_resting_target()`, derives where a parked task belongs from recorded facts, in this order: attempts
exhausted, an upstream cancelled, an upstream failed, a pending decision that names this task, an
upstream not yet verified, otherwise `revising` (if it has findings) or `ready`. The kernel re-runs it
whenever a relevant fact changes.

## State diagram

```mermaid
stateDiagram-v2
    [*] --> proposed
    proposed --> ready: approved
    proposed --> blocked: approved, upstream not verified
    proposed --> waiting_decision: approved, decision pending
    ready --> running: lease, budget reserved
    revising --> running: lease, budget reserved
    running --> verifying: result accepted
    running --> ready: lease expired
    running --> revising: lease expired during a revision
    running --> waiting_decision: lease expired, decision pending
    running --> failed: attempts exhausted
    verifying --> verified: evidence gate clear
    verifying --> revising: rejected, revisions left
    verifying --> waiting_decision: same failure twice
    verifying --> failed: revision limit
    ready --> blocked: upstream not verified
    ready --> waiting_decision: decision opened
    revising --> blocked: upstream not verified
    revising --> waiting_decision: decision opened
    blocked --> ready: all upstreams verified
    blocked --> revising: all upstreams verified
    blocked --> waiting_decision: decision opened
    waiting_decision --> ready: decision resolved
    waiting_decision --> revising: decision resolved
    waiting_decision --> blocked: upstream not verified
    verified --> [*]
    cancelled --> [*]
    failed --> [*]
```

Not drawn, to keep the picture readable: every non-terminal state can go to `cancelled` (owner cancel,
or a decision option whose action is `cancel`); `blocked -> blocked` (reason change, for example
`upstream_pending` to `upstream_cancelled`); and parked states can go to `failed` if `max_attempts` is
lowered between restarts. The exact table the code and the replayer both use:

| From | May go to |
|---|---|
| `proposed` | `ready`, `blocked`, `waiting_decision`, `cancelled` |
| `ready` | `blocked`, `waiting_decision`, `running`, `cancelled`, `failed` |
| `revising` | `blocked`, `waiting_decision`, `running`, `cancelled`, `failed` |
| `blocked` | `ready`, `revising`, `blocked`, `waiting_decision`, `cancelled`, `failed` |
| `waiting_decision` | `ready`, `revising`, `blocked`, `cancelled`, `failed` |
| `running` | `ready`, `revising`, `waiting_decision`, `verifying`, `cancelled`, `failed` |
| `verifying` | `revising`, `waiting_decision`, `verified`, `cancelled`, `failed` |
| `verified` | (terminal) |
| `cancelled` | (terminal) |
| `failed` | (terminal) |

## Invariants: where each is enforced and tested

| | Guard (file `relay_kernel/kernel.py` unless noted) | Test class |
|---|---|---|
| I1 | `evidence_gaps()` is the gate; `_transition()` refuses `verified` when it is not clear; `conclude_verification()` is the only caller that asks for `verified`; `record_check()` copies the artifact hash from the attempt; `run_verification()` builds the reviewer input from goal, criteria, artifact only; schema triggers `tasks_verified_needs_evidence` and `tasks_terminal_is_final` | `TestI1EvidenceGate` (10) |
| I2 | `_resting_target()` consults only decisions that name the task; `_open_decision()` validates the declared default; `tick()` applies the default only past a deadline and never for `keep_waiting`; `answer_decision()` is owner-only | `TestI2Decisions` (9) |
| I3 | `tick()` -> `_abandon()` -> `_rest()`; `lease_next()` and `_resting_target()` enforce `max_attempts`; `step()` resumes an interrupted verification | `TestI3CrashRecovery` (5, two with a real killed subprocess) |
| I4 | `report_result()` fencing: current epoch, live lease, not expired | `TestI4StaleResults` (6) |
| I5 | `submit()` / `_intake()` on the `intake` ledger | `TestI5IdempotentIntake` (5) |
| I6 | `_add_dep()` (self, cycle, unknown, already active); `_resting_target()`; cascade in `_transition()`; schema CHECK | `TestI6Dependencies` (8) |
| I7 | `conclude_verification()` (revision limit, fingerprint escalation); `lease_next()` reserves; `_settle_budget()` charges once | `TestI7BoundedIteration` (7) |
| I8 | `_intake()` creates every task as `proposed`; `_approve()` is the only exit; `_propose_child()` checks project and scope; `_reconcile()` skips `proposed` | `TestI8ProposedWork` (9) |
| I9 | `amend_criteria()` / `_amend_criteria()`; checks carry a `criteria_hash` | `TestI9CriteriaRatchet` (8) |
| I10 | `_tx()` + `_event()`; `replay.rebuild_from_events()`; append-only triggers | `TestI10Replay` (6) and the `tearDown` of every `KernelCase` test |
| I1, I4, I10 (plus oracles for I2, I3, I6, I7, I8) | checked after every one of 4,200 random operations | `TestRandomizedScenario` (30 seeds x 140 steps) |

Two things are stricter than the brief asked, on purpose:

- **Latest check wins.** The brief says "at least one passing check". Here the latest deterministic
  check and the latest independent review for the current artifact must both pass, so a later failing
  re-check cannot be outvoted by an earlier pass.
- **Evidence is bound to the criteria it was judged against.** Checks store a hash of the criteria at
  check time. If criteria change afterwards (owner edit, or an executor adding one), old checks stop
  counting.

## Test process, candidly

Tests were written first. The first run was red in the least informative way possible: 12 import
errors, because the package did not exist. After the kernel was written, all 75 tests passed on the
first run. A first-run green proves little, so each guard was then broken on purpose
(`tools/mutation_check.py`). First pass: 33 of 34 mutants killed, and two findings:

1. Removing the self-dependency check survived, because the cycle walk also catches it and the test
   only asserted "some `DependencyError`". The test now asserts the logged reason.
2. Making every pending decision block every task (an I2 violation) was caught only by an unrelated
   test. The original I2 test parked tasks B and C before the decision existed, so the buggy code path
   never ran. A second I2 test now submits, revises and crash-recovers work while the decision is
   pending, and the randomized test gained I2/I6 oracles.

One test was corrected before its first run: an I1 test assumed the second submitted task would be
leased next, but a `revising` task created earlier outranks it. The test was changed to give the new
task a higher priority; no assertion was weakened. Final suite: 76 tests.

## Full test output

`/usr/local/bin/python3.12 -m unittest discover -v`

```
test_digest_is_queued_in_the_outbox_once_per_distinct_content (tests.test_digest.TestDigestOutbox.test_digest_is_queued_in_the_outbox_once_per_distinct_content) ... ok
test_sections_are_disjoint_in_meaning_and_evidence_is_attached (tests.test_digest.TestDigestOutbox.test_sections_are_disjoint_in_meaning_and_evidence_is_attached) ... ok
test_event_log_is_append_only (tests.test_i10_replay.TestI10Replay.test_event_log_is_append_only) ... ok
test_every_state_change_has_its_event_in_the_same_transaction (tests.test_i10_replay.TestI10Replay.test_every_state_change_has_its_event_in_the_same_transaction)
A guard that fires late in a transaction must leave neither state nor state-events behind. ... ok
test_replay_detects_a_table_change_made_without_an_event (tests.test_i10_replay.TestI10Replay.test_replay_detects_a_table_change_made_without_an_event) ... ok
test_replay_reconstructs_exactly_the_table_state (tests.test_i10_replay.TestI10Replay.test_replay_reconstructs_exactly_the_table_state) ... ok
test_replay_refuses_a_log_containing_an_illegal_transition (tests.test_i10_replay.TestI10Replay.test_replay_refuses_a_log_containing_an_illegal_transition) ... ok
test_replay_works_from_a_cold_connection_with_only_the_events_table (tests.test_i10_replay.TestI10Replay.test_replay_works_from_a_cold_connection_with_only_the_events_table) ... ok
test_a_later_failing_check_supersedes_an_earlier_pass_on_the_same_artifact (tests.test_i1_evidence_gate.TestI1EvidenceGate.test_a_later_failing_check_supersedes_an_earlier_pass_on_the_same_artifact) ... ok
test_deterministic_check_alone_is_not_enough (tests.test_i1_evidence_gate.TestI1EvidenceGate.test_deterministic_check_alone_is_not_enough) ... ok
test_happy_path_verified_carries_both_kinds_of_evidence (tests.test_i1_evidence_gate.TestI1EvidenceGate.test_happy_path_verified_carries_both_kinds_of_evidence) ... ok
test_passing_checks_for_an_older_artifact_hash_do_not_count (tests.test_i1_evidence_gate.TestI1EvidenceGate.test_passing_checks_for_an_older_artifact_hash_do_not_count) ... ok
test_raw_sql_cannot_mark_a_task_verified_without_evidence (tests.test_i1_evidence_gate.TestI1EvidenceGate.test_raw_sql_cannot_mark_a_task_verified_without_evidence) ... ok
test_review_alone_is_not_enough (tests.test_i1_evidence_gate.TestI1EvidenceGate.test_review_alone_is_not_enough) ... ok
test_review_by_the_executor_identity_does_not_count (tests.test_i1_evidence_gate.TestI1EvidenceGate.test_review_by_the_executor_identity_does_not_count) ... ok
test_reviewer_input_has_goal_criteria_artifact_and_nothing_else (tests.test_i1_evidence_gate.TestI1EvidenceGate.test_reviewer_input_has_goal_criteria_artifact_and_nothing_else) ... ok
test_self_reviewing_configuration_never_reaches_verified (tests.test_i1_evidence_gate.TestI1EvidenceGate.test_self_reviewing_configuration_never_reaches_verified) ... ok
test_verified_is_terminal (tests.test_i1_evidence_gate.TestI1EvidenceGate.test_verified_is_terminal) ... ok
test_deadline_resolves_to_the_declared_default_not_the_recommendation (tests.test_i2_decisions.TestI2Decisions.test_deadline_resolves_to_the_declared_default_not_the_recommendation) ... ok
test_default_keep_waiting_never_resolves_however_long_we_wait (tests.test_i2_decisions.TestI2Decisions.test_default_keep_waiting_never_resolves_however_long_we_wait) ... ok
test_default_must_be_keep_waiting_or_a_declared_option (tests.test_i2_decisions.TestI2Decisions.test_default_must_be_keep_waiting_or_a_declared_option) ... ok
test_no_deadline_means_no_auto_resolution_even_with_a_concrete_default (tests.test_i2_decisions.TestI2Decisions.test_no_deadline_means_no_auto_resolution_even_with_a_concrete_default) ... ok
test_only_the_owner_may_answer (tests.test_i2_decisions.TestI2Decisions.test_only_the_owner_may_answer) ... ok
test_owner_answer_releases_the_task (tests.test_i2_decisions.TestI2Decisions.test_owner_answer_releases_the_task) ... ok
test_pending_decision_blocks_only_its_own_tasks (tests.test_i2_decisions.TestI2Decisions.test_pending_decision_blocks_only_its_own_tasks) ... ok
test_task_stays_waiting_until_every_blocking_decision_is_resolved (tests.test_i2_decisions.TestI2Decisions.test_task_stays_waiting_until_every_blocking_decision_is_resolved) ... ok
test_work_that_arrives_or_is_re_parked_while_a_decision_is_pending_still_flows (tests.test_i2_decisions.TestI2Decisions.test_work_that_arrives_or_is_re_parked_while_a_decision_is_pending_still_flows) ... ok
test_abandoned_lease_expires_and_the_task_is_retried (tests.test_i3_crash_recovery.TestI3CrashRecovery.test_abandoned_lease_expires_and_the_task_is_retried) ... ok
test_crash_between_report_and_verdict_resumes_verification (tests.test_i3_crash_recovery.TestI3CrashRecovery.test_crash_between_report_and_verdict_resumes_verification) ... ok
test_process_kill_mid_transaction_leaves_no_partial_state (tests.test_i3_crash_recovery.TestI3CrashRecovery.test_process_kill_mid_transaction_leaves_no_partial_state) ... ok
test_real_process_kill_while_holding_a_lease (tests.test_i3_crash_recovery.TestI3CrashRecovery.test_real_process_kill_while_holding_a_lease) ... ok
test_total_attempts_are_bounded (tests.test_i3_crash_recovery.TestI3CrashRecovery.test_total_attempts_are_bounded) ... ok
test_duplicate_report_is_rejected (tests.test_i4_stale_results.TestI4StaleResults.test_duplicate_report_is_rejected) ... ok
test_never_issued_epoch_is_rejected (tests.test_i4_stale_results.TestI4StaleResults.test_never_issued_epoch_is_rejected) ... ok
test_old_epoch_is_rejected_after_the_task_was_re_leased (tests.test_i4_stale_results.TestI4StaleResults.test_old_epoch_is_rejected_after_the_task_was_re_leased) ... ok
test_report_after_lease_expiry_is_rejected_even_before_any_sweep (tests.test_i4_stale_results.TestI4StaleResults.test_report_after_lease_expiry_is_rejected_even_before_any_sweep) ... ok
test_report_for_a_cancelled_task_is_rejected (tests.test_i4_stale_results.TestI4StaleResults.test_report_for_a_cancelled_task_is_rejected) ... ok
test_report_just_before_expiry_is_accepted (tests.test_i4_stale_results.TestI4StaleResults.test_report_just_before_expiry_is_accepted) ... ok
test_body_equality_is_structural_not_textual (tests.test_i5_intake.TestI5IdempotentIntake.test_body_equality_is_structural_not_textual) ... ok
test_idempotency_key_is_scoped_to_the_principal (tests.test_i5_intake.TestI5IdempotentIntake.test_idempotency_key_is_scoped_to_the_principal) ... ok
test_idempotent_after_the_task_has_progressed (tests.test_i5_intake.TestI5IdempotentIntake.test_idempotent_after_the_task_has_progressed) ... ok
test_same_key_with_a_different_body_is_a_conflict_that_preserves_the_original (tests.test_i5_intake.TestI5IdempotentIntake.test_same_key_with_a_different_body_is_a_conflict_that_preserves_the_original) ... ok
test_same_submission_twice_returns_the_same_task_and_one_intake_event (tests.test_i5_intake.TestI5IdempotentIntake.test_same_submission_twice_returns_the_same_task_and_one_intake_event) ... ok
test_cancelling_upstream_blocks_dependants_and_never_completes_them (tests.test_i6_dependencies.TestI6Dependencies.test_cancelling_upstream_blocks_dependants_and_never_completes_them) ... ok
test_cancelling_upstream_of_an_already_ready_dependant (tests.test_i6_dependencies.TestI6Dependencies.test_cancelling_upstream_of_an_already_ready_dependant) ... ok
test_cycles_are_rejected_at_registration (tests.test_i6_dependencies.TestI6Dependencies.test_cycles_are_rejected_at_registration) ... ok
test_dependant_becomes_ready_only_when_all_upstreams_are_verified (tests.test_i6_dependencies.TestI6Dependencies.test_dependant_becomes_ready_only_when_all_upstreams_are_verified) ... ok
test_dependencies_cannot_be_added_to_a_running_task (tests.test_i6_dependencies.TestI6Dependencies.test_dependencies_cannot_be_added_to_a_running_task) ... ok
test_self_dependency_is_rejected (tests.test_i6_dependencies.TestI6Dependencies.test_self_dependency_is_rejected) ... ok
test_unknown_upstream_is_rejected (tests.test_i6_dependencies.TestI6Dependencies.test_unknown_upstream_is_rejected) ... ok
test_upstream_in_revision_keeps_dependant_blocked (tests.test_i6_dependencies.TestI6Dependencies.test_upstream_in_revision_keeps_dependant_blocked) ... ok
test_an_attempt_is_settled_exactly_once_across_crash_recovery (tests.test_i7_bounded_iteration.TestI7BoundedIteration.test_an_attempt_is_settled_exactly_once_across_crash_recovery) ... ok
test_budget_is_reserved_before_an_attempt_runs (tests.test_i7_bounded_iteration.TestI7BoundedIteration.test_budget_is_reserved_before_an_attempt_runs) ... ok
test_default_is_one_draft_plus_two_revisions (tests.test_i7_bounded_iteration.TestI7BoundedIteration.test_default_is_one_draft_plus_two_revisions) ... ok
test_escalation_answered_abandon_cancels (tests.test_i7_bounded_iteration.TestI7BoundedIteration.test_escalation_answered_abandon_cancels) ... ok
test_escalation_answered_retry_gives_exactly_one_more_bounded_run (tests.test_i7_bounded_iteration.TestI7BoundedIteration.test_escalation_answered_retry_gives_exactly_one_more_bounded_run) ... ok
test_revision_limit_is_configurable (tests.test_i7_bounded_iteration.TestI7BoundedIteration.test_revision_limit_is_configurable) ... ok
test_same_failure_fingerprint_twice_escalates_instead_of_looping (tests.test_i7_bounded_iteration.TestI7BoundedIteration.test_same_failure_fingerprint_twice_escalates_instead_of_looping) ... ok
test_child_cannot_be_planted_in_another_project (tests.test_i8_proposed_work.TestI8ProposedWork.test_child_cannot_be_planted_in_another_project) ... ok
test_child_waits_for_the_parent_artifact_to_be_verified (tests.test_i8_proposed_work.TestI8ProposedWork.test_child_waits_for_the_parent_artifact_to_be_verified) ... ok
test_children_enter_as_proposed_inherit_project_and_do_not_run (tests.test_i8_proposed_work.TestI8ProposedWork.test_children_enter_as_proposed_inherit_project_and_do_not_run) ... ok
test_human_approval_promotes_and_agents_cannot_approve (tests.test_i8_proposed_work.TestI8ProposedWork.test_human_approval_promotes_and_agents_cannot_approve) ... ok
test_only_approval_events_ever_precede_leaving_proposed (tests.test_i8_proposed_work.TestI8ProposedWork.test_only_approval_events_ever_precede_leaving_proposed) ... ok
test_policy_rule_can_promote_a_proposal (tests.test_i8_proposed_work.TestI8ProposedWork.test_policy_rule_can_promote_a_proposal) ... ok
test_reproposing_the_same_child_across_revisions_is_idempotent (tests.test_i8_proposed_work.TestI8ProposedWork.test_reproposing_the_same_child_across_revisions_is_idempotent) ... ok
test_scope_widening_is_rejected_and_logged_without_losing_the_rest (tests.test_i8_proposed_work.TestI8ProposedWork.test_scope_widening_is_rejected_and_logged_without_losing_the_rest) ... ok
test_submission_by_an_untrusted_principal_is_only_proposed (tests.test_i8_proposed_work.TestI8ProposedWork.test_submission_by_an_untrusted_principal_is_only_proposed) ... ok
test_an_agent_may_not_touch_another_tasks_criteria (tests.test_i9_criteria_ratchet.TestI9CriteriaRatchet.test_an_agent_may_not_touch_another_tasks_criteria) ... ok
test_criteria_of_a_verified_task_are_frozen (tests.test_i9_criteria_ratchet.TestI9CriteriaRatchet.test_criteria_of_a_verified_task_are_frozen) ... ok
test_direct_amendment_by_the_leased_executor (tests.test_i9_criteria_ratchet.TestI9CriteriaRatchet.test_direct_amendment_by_the_leased_executor) ... ok
test_evidence_gathered_under_old_criteria_stops_counting_when_criteria_change (tests.test_i9_criteria_ratchet.TestI9CriteriaRatchet.test_evidence_gathered_under_old_criteria_stops_counting_when_criteria_change) ... ok
test_executor_deleting_a_criterion_is_rejected_and_logged (tests.test_i9_criteria_ratchet.TestI9CriteriaRatchet.test_executor_deleting_a_criterion_is_rejected_and_logged) ... ok
test_executor_editing_a_criterion_is_rejected_even_alongside_an_addition (tests.test_i9_criteria_ratchet.TestI9CriteriaRatchet.test_executor_editing_a_criterion_is_rejected_even_alongside_an_addition) ... ok
test_executor_may_add_criteria_with_its_result (tests.test_i9_criteria_ratchet.TestI9CriteriaRatchet.test_executor_may_add_criteria_with_its_result) ... ok
test_only_the_owner_may_loosen (tests.test_i9_criteria_ratchet.TestI9CriteriaRatchet.test_only_the_owner_may_loosen) ... ok
test_random_interleavings_preserve_i1_i4_i10 (tests.test_randomized.TestRandomizedScenario.test_random_interleavings_preserve_i1_i4_i10) ... 
    randomized totals over 30 seeds x 140 steps: {'accepted': 144, 'rejected': 596, 'verified': 59, 'crashes': 166, 'conflicts': 56, 'refused': 162} ... ok

----------------------------------------------------------------------
Ran 76 tests in 2.452s

OK
```

## Do the tests bite? (mutation check)

`/usr/local/bin/python3.12 tools/mutation_check.py`. Each line is one guard broken in a throw-away
copy, the number of failing or erroring tests, and the test classes that went red.

```
KILLED   | I1 reviewer independence dropped (gate + trigger) | 24 red | TestI1EvidenceGate, TestRandomizedScenario
KILLED   | I1 checks for any artifact hash count (gate + trigger) | 6 red | TestI1EvidenceGate, TestI9CriteriaRatchet, TestRandomizedScenario
KILLED   | I1 conclude ignores the gate (transition guard must still catch it) | 51 red | TestI10Replay, TestI1EvidenceGate, TestI2Decisions, TestI6Dependencies, TestI7BoundedIteration, TestI8ProposedWork, TestI9CriteriaRatchet, TestRandomizedScenario
KILLED   | I1 reviewer is shown the self-assessment | 1 red | TestI1EvidenceGate
KILLED   | I1 reviewer is shown the previous findings | 1 red | TestI1EvidenceGate
KILLED   | I2 any pending decision blocks every task | 31 red | TestI10Replay, TestI2Decisions, TestRandomizedScenario
KILLED   | I2 deadline resolves to the recommendation instead of the default | 1 red | TestI2Decisions
KILLED   | I2 keep_waiting defaults are resolved at the deadline (to the recommendation) | 2 red | TestI2Decisions
KILLED   | I3 expired leases are never swept | 7 red | TestI10Replay, TestI2Decisions, TestI3CrashRecovery, TestI4StaleResults, TestI7BoundedIteration
KILLED   | I3 attempts are unbounded | 8 red | TestI3CrashRecovery, TestRandomizedScenario
KILLED   | I4 epoch is not compared | 1 red | TestI4StaleResults
KILLED   | I4 lease expiry is not checked on report | 16 red | TestI4StaleResults, TestRandomizedScenario
KILLED   | I4 refusal does not roll back (commit instead) | 1 red | TestI10Replay
KILLED   | I5 different body silently returns the original | 2 red | TestI5IdempotentIntake, TestRandomizedScenario
KILLED   | I5 no dedupe lookup (always create) | 40 red | TestI10Replay, TestI5IdempotentIntake, TestI8ProposedWork, TestRandomizedScenario
KILLED   | I6 cycle check removed | 1 red | TestI6Dependencies
KILLED   | I6 self-dependency check removed (python guard only) | 1 red | TestI6Dependencies
KILLED   | I6 cancelled upstream not treated specially | 27 red | TestI6Dependencies, TestRandomizedScenario
KILLED   | I6 ready when ANY upstream verified | 14 red | TestI6Dependencies, TestRandomizedScenario
KILLED   | I6 terminal transitions do not re-park dependants | 25 red | TestI10Replay, TestI2Decisions, TestI6Dependencies, TestI8ProposedWork, TestRandomizedScenario
KILLED   | I7 same-fingerprint escalation removed | 4 red | TestI1EvidenceGate, TestI7BoundedIteration
KILLED   | I7 revision limit removed | 5 red | TestI7BoundedIteration
KILLED   | I7 settle is not once-only | 1 red | TestI7BoundedIteration
KILLED   | I7 lease ignores remaining budget | 1 red | TestI7BoundedIteration
KILLED   | I8 scope containment removed | 1 red | TestI8ProposedWork
KILLED   | I8 project inheritance not enforced | 1 red | TestI8ProposedWork
KILLED   | I8 reconcile also promotes proposed tasks | 5 red | TestI8ProposedWork
KILLED   | I8 anyone may approve | 1 red | TestI8ProposedWork
KILLED   | I8 untrusted submissions are auto-approved | 1 red | TestI8ProposedWork
KILLED   | I9 ratchet removed | 3 red | TestI9CriteriaRatchet
KILLED   | I9 any principal may amend any task | 1 red | TestI9CriteriaRatchet
KILLED   | I10 criteria change written without its event | 38 red | TestI10Replay, TestI9CriteriaRatchet, TestRandomizedScenario
KILLED   | I10 attempt counter bumped without being derivable (extra increment) | 92 red | TestDigestOutbox, TestI10Replay, TestI1EvidenceGate, TestI2Decisions, TestI3CrashRecovery, TestI4StaleResults, TestI5IdempotentIntake, TestI6Dependencies, TestI7BoundedIteration, TestI8ProposedWork, TestI9CriteriaRatchet, TestRandomizedScenario
KILLED   | I10 events table loses append-only triggers | 2 red | TestI10Replay
KILLED   | I1 earliest check wins instead of latest | 1 red | TestI1EvidenceGate
KILLED   | I1/I9 evidence not bound to the criteria it was checked against | 1 red | TestI9CriteriaRatchet
KILLED   | I2 non-owner may answer a decision | 1 red | TestI2Decisions
KILLED   | I3 task is not re-parked after its lease is abandoned | 35 red | TestI10Replay, TestI2Decisions, TestI3CrashRecovery, TestI4StaleResults, TestI7BoundedIteration, TestRandomizedScenario
KILLED   | I6 dependencies may be added to running tasks | 15 red | TestI6Dependencies, TestRandomizedScenario
KILLED   | I8 child may run before its proposing artifact is verified | 1 red | TestI8ProposedWork
KILLED   | I10 replay does not validate transitions | 1 red | TestI10Replay
KILLED   | I10 replay ignores criteria.replaced | 16 red | TestI10Replay, TestI9CriteriaRatchet, TestRandomizedScenario
survivors: 0 of 42
```

## Demo output

`/usr/local/bin/python3.12 demo.py`

```
TIMELINE (every line is one row of the append-only event log)
    time  task actor       event
t+    0s  t1   owner       intake accepted (external_id=idea-001)
t+    0s  t1   owner       created as proposed: Decompose into verifiable tasks: "try knowledge distillation from the production model in week one, then decay the distillation-loss weight"
t+    0s  t1   owner       approved via trusted_principal
t+    0s  t1   owner       proposed -> ready
t+    0s  t1   worker      attempt #1 leased for executor-A (1 budget unit reserved)
t+    0s  t1   worker      ready -> running
t+   90s  t1   executor-A  artifact reported sha256:b8bc56e6b2d8
t+   90s  -    executor-A  budget settled once for attempt 1 (1 unit, project catchup)
t+   90s  t2   executor-A  intake accepted (external_id=t1/a)
t+   90s  t2   executor-A  created as proposed: (a) Literature and baseline note on distillation from a production model  [proposed under t1]
t+   90s  t2   executor-A  depends on t1
t+   90s  t2   policy      approved via policy
t+   90s  t2   policy      proposed -> blocked (upstream_pending)
t+   90s  t3   executor-A  intake accepted (external_id=t1/b)
t+   90s  t3   executor-A  created as proposed: (b) Experiment plan: week-one distillation, then decay the distillation-loss weight  [proposed under t1]
t+   90s  t3   executor-A  depends on t1
t+   90s  t3   policy      approved via policy
t+   90s  t3   policy      proposed -> blocked (upstream_pending)
t+   90s  t4   executor-A  intake accepted (external_id=t1/c)
t+   90s  t4   executor-A  created as proposed: (c) Publish the write-up of the plan and its results  [proposed under t1]
t+   90s  t4   executor-A  depends on t2
t+   90s  t4   executor-A  depends on t3
t+   90s  -    executor-A  decision #1 opened: Publish the distillation write-up outside the team? blocks t4; recommended publish; if unanswered: keep_waiting
t+   90s  t4   executor-A  depends on t1
t+   90s  t4   policy      approved via policy
t+   90s  t4   policy      proposed -> waiting_decision
t+   90s  t1   executor-A  running -> verifying
t+   90s  t1   checker-ci  check deterministic: PASS  [cmd='lint-artifact --min-lines 4' exit_code=0]
t+  110s  t1   reviewer-B  check review: PASS  [review of 2 criteria, 0 unmet]
t+  110s  t1   kernel      verifying -> verified
t+  110s  t2   kernel      blocked -> ready
t+  110s  t3   kernel      blocked -> ready
t+  110s  t2   worker      attempt #1 leased for executor-A (1 budget unit reserved)
t+  110s  t2   worker      ready -> running
t+  200s  t2   executor-A  artifact reported sha256:790e42fee815
t+  200s  -    executor-A  budget settled once for attempt 2 (1 unit, project catchup)
t+  200s  t2   executor-A  running -> verifying
t+  200s  t2   checker-ci  check deterministic: PASS  [cmd='lint-artifact --min-lines 4' exit_code=0]
t+  220s  t2   reviewer-B  check review: PASS  [review of 2 criteria, 0 unmet]
t+  220s  t2   kernel      verifying -> verified
t+  220s  t3   worker      attempt #1 leased for executor-A (1 budget unit reserved)
t+  220s  t3   worker      ready -> running
t+  310s  t3   executor-A  artifact reported sha256:f960d9d7e47f
t+  310s  -    executor-A  budget settled once for attempt 3 (1 unit, project catchup)
t+  310s  t3   executor-A  running -> verifying
t+  310s  t3   checker-ci  check deterministic: PASS  [cmd='lint-artifact --min-lines 4' exit_code=0]
t+  330s  t3   reviewer-B  check review: FAIL  [review of 3 criteria, 1 unmet]
t+  330s  t3   kernel      verification failed, outcome=revise: c1 not met: missing a time-based split (the plan uses a random split)
t+  330s  t3   kernel      verifying -> revising
t+  330s  t3   worker      attempt #2 leased for executor-A (1 budget unit reserved)
t+  330s  t3   worker      revising -> running
t+  420s  t3   executor-A  artifact reported sha256:1c52ba4acb38
t+  420s  -    executor-A  budget settled once for attempt 4 (1 unit, project catchup)
t+  420s  t3   executor-A  running -> verifying
t+  420s  t3   checker-ci  check deterministic: PASS  [cmd='lint-artifact --min-lines 4' exit_code=0]
t+  440s  t3   reviewer-B  check review: PASS  [review of 3 criteria, 0 unmet]
t+  440s  t3   kernel      verifying -> verified
t+ 4040s  -    kernel      digest queued in the outbox

worker steps taken: 4; steps possible one hour later without the owner: 0
event replay reproduces the task table: True
budget for catchup: 4 spent, 0 reserved, of 50

DIGEST for project: catchup

VERIFIED WITH EVIDENCE (3)
  [t1] Decompose into verifiable tasks: "try knowledge distillation from the production model in week one, then decay the distillation-loss weight"
        artifact sha256:b8bc56e6b2d8adf2
        deterministic pass by checker-ci: cmd='lint-artifact --min-lines 4' exit_code=0
        review        pass by reviewer-B: review of 2 criteria, 0 unmet
  [t2] (a) Literature and baseline note on distillation from a production model
        artifact sha256:790e42fee81538fb
        deterministic pass by checker-ci: cmd='lint-artifact --min-lines 4' exit_code=0
        review        pass by reviewer-B: review of 2 criteria, 0 unmet
  [t3] (b) Experiment plan: week-one distillation, then decay the distillation-loss weight
        artifact sha256:1c52ba4acb38bf13
        deterministic pass by checker-ci: cmd='lint-artifact --min-lines 4' exit_code=0
        review        pass by reviewer-B: review of 3 criteria, 0 unmet

WAITING ON YOU (1)
  decision #1: Publish the distillation write-up outside the team?
        options: keep_internal (cancel), publish (proceed)
        recommended: publish   if unanswered: keep_waiting
        blocks: t4

NOT DONE (1)
  [t4] (c) Publish the write-up of the plan and its results
        state: waiting_decision
```

While building the demo, my first mock artifact for task (a) was one line shorter than the mock
checker required. The kernel revised once, saw the identical failure fingerprint, and escalated to a
decision instead of looping. That was a bug in the mock, and the kernel did what I7 says.

## Limitations and design questions

### Things this spike does not do

- **Identity is nominal.** `principal`, `executor` and reviewer `actor` are strings supplied by the
  caller. "Reviewer differs from executor" is string inequality; two identities backed by the same
  model pass. Owner-only rules (approve, answer, loosen criteria, set budget) are equally unauthenticated.
- **The fencing token is not a capability.** Anyone who knows `(task_id, epoch)` can report a result.
- **No lease renewal.** An executor that runs longer than `lease_seconds` has its result rejected, and
  the attempt is still charged. There is no heartbeat.
- **Verification is not leased or budgeted.** A crash between report and verdict is recovered by
  running the verifier again (at-least-once, duplicate checks recorded). Two workers could verify the
  same task at once. Verifier cost is not counted against any budget.
- **Replay covers tasks only.** Attempts, checks, decisions and budgets are not rebuilt, and artifact
  text is not in the log (only its hash). `rebuild_from_events()` compares; it does not repair.
- **The outbox is only a queue.** Nothing delivers or acknowledges. Dedupe is by content hash, so an
  unchanged digest is never queued again, even days later.
- **"Single writer" is a convention.** `BEGIN IMMEDIATE` serialises writers but does not exclude a
  second kernel process, which could run with a different `Config`. No leader lock.
- **Liveness depends on `tick()`.** An expired lease stays `leased` and its task `running` until
  something sweeps. Reports are refused in that window, but nothing else can pick the task up.
- **No fairness.** Strict priority, then creation order. A `revising` task outranks newer work.
- **Event payloads have no schema version.**

### Places where SQLite was awkward

- **"Rejected and logged" fights atomicity.** A refusal must roll back all state yet still leave an
  event. That needs a second transaction after the rollback; if the process dies between the two, the
  refusal is silently unlogged (state is still correct). It also means `events.task_id` cannot be a
  foreign key, because an intake refusal can refer to a task that was never created.
- **Partial refusals needed SAVEPOINTs.** "Reject this proposed child but accept the result" cannot be
  expressed with one transaction alone.
- **Python's `sqlite3` transaction handling had to be switched off** (`isolation_level=None`) to get
  explicit `BEGIN IMMEDIATE`; `executescript` also commits implicitly.
- **Triggers duplicate logic in a second language.** The `verified` trigger can say "a passing check of
  each kind exists" but not "latest check wins" or "same criteria hash" without becoming unreadable.
  The Python gate is the real rule; the trigger is a weaker backstop, and it surfaces as
  `sqlite3.IntegrityError`, not as a domain error.
- **JSON as TEXT.** Hashes are only stable because every write goes through one canonical encoder.
  `criteria_hash` is a hash of the stored text, so any other writer would silently break evidence.
- **Durability.** `synchronous=NORMAL` under WAL can lose the last commits on power failure (not on a
  process kill, which the tests cover). A lost report commit just looks like a lost lease.
- **Gap-free `seq`** holds only because there is one writer and rollbacks undo the AUTOINCREMENT.

### Places where the lease model was awkward

- **Epoch and attempt identity overlap.** Because `(task_id, epoch)` identifies exactly one attempt
  row, a stale epoch is already caught by "that attempt is no longer leased". The mutation check
  showed this: removing the epoch comparison only changed the refusal reason. The explicit epoch check
  is kept as the readable rule, but one of the two is redundant.
- **Expiry boundary.** A report at exactly `lease_expires` is refused, and the sweep abandons at
  `lease_expires <= now`, so there is no instant where a report is accepted and the lease is also
  sweepable. This relies on one clock; with a wall clock that can step backwards it does not hold.
- **Abandoned attempts are charged, not refunded.** Compute was probably spent. The cost: a crash loop
  burns budget, bounded only by `max_attempts`.
- **Two counters bound the loop.** `max_revisions` (verifier rejections) and `max_attempts` (all runs,
  crashes included) interact; a task that crashes three times gets fewer revisions.
- **Escalation consumes a revision slot**, so "retry" after an escalation still respects
  `1 + max_revisions` runs. A human cannot currently grant extra revisions.

### Design questions for the real build

1. **When do agent-proposed children become real?** Here they are created as `proposed` the moment
   the parent reports, and they depend on the parent, so they cannot run until the proposing artifact
   is verified. If the parent ends `failed`, they are left `blocked (upstream_failed)`. This models
   the parent as a planner. It cannot express "parent is an umbrella that completes when its children
   do". The policy rule is evaluated once, at proposal time.
2. **Should budget exhaustion be a visible state?** Now a task in a project with no budget simply
   stays `ready` and is never leased; there is no event and the digest does not say why. A
   `blocked (budget_exhausted)` reason is awkward because parking reasons are derived when facts
   change, and budget changes on every attempt.
3. **Cancellation cascades one level.** Direct dependants become `blocked (upstream_cancelled)`;
   their own dependants stay `blocked (upstream_pending)` forever. There is also no way to remove a
   dependency or un-cancel, so `upstream_cancelled` is a dead end until the owner cancels or resubmits.
4. **Decisions outlive their tasks.** A decision whose blocked tasks have all become terminal stays
   `pending` and keeps appearing under "waiting on you".
5. **A decision opened on a running task does not interrupt it.** It takes effect the next time the
   task is parked. A `cancel` answer does abandon the live attempt.
6. **Failure fingerprints are exact-match** over sorted finding strings. A model reviewer that
   rephrases the same objection defeats the loop detection. Findings probably need stable codes, for
   example the id of the unmet criterion.
7. **Idempotency hashes the whole body.** A retry that reorders `depends_on` is a conflict. A
   duplicate submit returns the original task even after it was cancelled; there is no resubmit path.
8. **"State unchanged" in I4 means the tables.** The refusal itself is one new event.
9. **Config is not in the log.** Replay is config-free because outcomes are recorded, which is good,
   but lowering `max_attempts` between restarts can fail tasks that were fine before.
10. **The approval policy runs inside the write transaction.** It must stay pure and fast; an
    exception in it aborts the whole result report.
