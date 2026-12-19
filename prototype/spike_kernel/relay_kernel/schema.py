"""SQLite schema. One file, WAL, foreign keys on. JSON is stored as TEXT.

Some invariants have a second line of defence here, below the Python guards:
  * events are append-only (I10)            -> triggers events_no_update / events_no_delete
  * terminal states never change (I1, I6)   -> trigger tasks_terminal_is_final
  * `verified` needs evidence rows (I1)     -> trigger tasks_verified_needs_evidence
  * no self-dependency (I6)                 -> CHECK on deps
  * one live lease per task (I3, I4)        -> partial unique index attempts_one_live_lease
"""

SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
  seq              INTEGER PRIMARY KEY,            -- creation order; id is 't<seq>'
  id               TEXT NOT NULL UNIQUE,
  project          TEXT NOT NULL,
  goal             TEXT NOT NULL,
  criteria         TEXT NOT NULL,                  -- JSON [{"id","text"}]
  state            TEXT NOT NULL CHECK (state IN ('proposed','ready','running','verifying','verified',
                                     'revising','waiting_decision','blocked','cancelled','failed')),
  reason           TEXT,                           -- why blocked / failed / cancelled
  priority         INTEGER NOT NULL DEFAULT 0,
  parent_id        TEXT REFERENCES tasks(id),
  data_scope       TEXT NOT NULL,                  -- JSON sorted list of scope labels
  attempt_count    INTEGER NOT NULL DEFAULT 0,
  revision_count   INTEGER NOT NULL DEFAULT 0,
  epoch            INTEGER NOT NULL DEFAULT 0,     -- fencing counter, +1 per lease
  artifact_hash    TEXT,                           -- the CURRENT artifact (latest accepted result)
  findings         TEXT,                           -- JSON, latest verifier findings (for the executor)
  last_fingerprint TEXT                            -- hash of the latest failure, for loop detection
);
CREATE TABLE IF NOT EXISTS intake (                -- idempotency ledger (I5)
  principal TEXT NOT NULL, external_id TEXT NOT NULL, body_hash TEXT NOT NULL,
  task_id TEXT NOT NULL REFERENCES tasks(id),
  PRIMARY KEY (principal, external_id)
);
CREATE TABLE IF NOT EXISTS deps (
  task_id TEXT NOT NULL REFERENCES tasks(id), upstream_id TEXT NOT NULL REFERENCES tasks(id),
  PRIMARY KEY (task_id, upstream_id), CHECK (task_id <> upstream_id)
);
CREATE TABLE IF NOT EXISTS attempts (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  task_id         TEXT NOT NULL REFERENCES tasks(id),
  epoch           INTEGER NOT NULL,
  executor        TEXT NOT NULL,                   -- identity that produces the artifact
  lease_owner     TEXT NOT NULL,                   -- worker process holding the lease
  lease_expires   REAL NOT NULL,
  input_digest    TEXT NOT NULL,
  artifact_hash   TEXT,
  self_assessment TEXT,                            -- kept for the owner, never shown to the reviewer
  status          TEXT NOT NULL CHECK (status IN ('leased','reported','abandoned')),
  settled         INTEGER NOT NULL DEFAULT 0 CHECK (settled IN (0,1)),  -- budget charged? (I7)
  UNIQUE (task_id, epoch)
);
CREATE UNIQUE INDEX IF NOT EXISTS attempts_one_live_lease ON attempts(task_id) WHERE status = 'leased';
CREATE TABLE IF NOT EXISTS artifacts (hash TEXT PRIMARY KEY, content TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS checks (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  attempt_id    INTEGER NOT NULL REFERENCES attempts(id),
  task_id       TEXT NOT NULL REFERENCES tasks(id),
  artifact_hash TEXT NOT NULL,                     -- what exactly was checked
  criteria_hash TEXT NOT NULL,                     -- against which acceptance criteria
  kind          TEXT NOT NULL CHECK (kind IN ('deterministic','review')),
  actor         TEXT NOT NULL,
  verdict       TEXT NOT NULL CHECK (verdict IN ('pass','fail')),
  evidence_ref  TEXT NOT NULL,
  findings      TEXT NOT NULL DEFAULT '[]',
  ts            REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS decisions (
  id             INTEGER PRIMARY KEY AUTOINCREMENT,
  question       TEXT NOT NULL,
  options        TEXT NOT NULL,                    -- JSON {option: 'proceed'|'cancel'}
  recommendation TEXT,
  default_action TEXT NOT NULL,                    -- 'keep_waiting' or one of the options
  deadline       REAL,                             -- when the default applies; NULL = never
  status         TEXT NOT NULL CHECK (status IN ('pending','answered','defaulted')),
  answer         TEXT,
  opened_by      TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS decision_blocks (
  decision_id INTEGER NOT NULL REFERENCES decisions(id), task_id TEXT NOT NULL REFERENCES tasks(id),
  PRIMARY KEY (decision_id, task_id)
);
CREATE TABLE IF NOT EXISTS budgets (               -- attempt units per project (I7)
  project TEXT PRIMARY KEY, limit_units INTEGER NOT NULL,
  reserved INTEGER NOT NULL DEFAULT 0 CHECK (reserved >= 0),
  spent INTEGER NOT NULL DEFAULT 0,
  CHECK (reserved + spent <= limit_units)
);
CREATE TABLE IF NOT EXISTS outbox (                -- digests waiting to be delivered by something else
  id INTEGER PRIMARY KEY AUTOINCREMENT, created REAL NOT NULL, kind TEXT NOT NULL,
  dedupe_key TEXT NOT NULL UNIQUE, body TEXT NOT NULL, delivered INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS events (
  seq     INTEGER PRIMARY KEY AUTOINCREMENT,
  ts      REAL NOT NULL,
  actor   TEXT NOT NULL,
  type    TEXT NOT NULL,
  task_id TEXT,                                    -- not a foreign key: refusals may precede the task
  payload TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON events
BEGIN SELECT RAISE(ABORT, 'events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events
BEGIN SELECT RAISE(ABORT, 'events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS tasks_terminal_is_final BEFORE UPDATE OF state ON tasks
WHEN OLD.state IN ('verified','cancelled','failed') AND NEW.state <> OLD.state
BEGIN SELECT RAISE(ABORT, 'terminal task states are final'); END;
CREATE TRIGGER IF NOT EXISTS tasks_verified_needs_evidence BEFORE UPDATE OF state ON tasks
WHEN NEW.state = 'verified' AND (
  NOT EXISTS (SELECT 1 FROM checks c WHERE c.task_id = NEW.id AND c.artifact_hash = NEW.artifact_hash
              AND c.kind = 'deterministic' AND c.verdict = 'pass')
  OR NOT EXISTS (SELECT 1 FROM checks c JOIN attempts a ON a.task_id = NEW.id AND a.epoch = NEW.epoch
              WHERE c.task_id = NEW.id AND c.artifact_hash = NEW.artifact_hash
              AND c.kind = 'review' AND c.verdict = 'pass' AND c.actor <> a.executor))
BEGIN SELECT RAISE(ABORT, 'I1: verified requires deterministic + independent review evidence'); END;
"""
