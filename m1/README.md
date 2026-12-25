# relay — milestone 1 walking skeleton

Status 2026-12-19: tested locally and **deployed on the Air behind the fixed-verb gate** (`deploy/`). Muse has
filed through it with its restricted key, and one request went Muse → ledger → Claude Code on the Pro (no
tools, text answer) → Muse. A later request was answered from a read-only copy of a repository's committed
files (`argv_in_tree`). The worker runs on a one-minute timer on the Pro (`deploy/install-worker.sh`), with a daily limit and a stop file. No Codex or ChatGPT call has been made through it, and no task that changes files has run. `deploy/worker.example.json` shows the worker's side.

What it is: the smallest control plane that makes "say it to Muse, an agent does it, read the result back from
Muse" one traceable loop. About 1,150 lines of Python, standard library only, Python 3.9+ (the Air's system
Python is 3.9.6 with SQLite 3.51 and FTS5, checked).

```mermaid
flowchart LR
  O[Owner] -->|speaks| M[Muse]
  M -->|restricted SSH key: submit / digest / inbox / answer| G[relay.gate on the Air]
  G --> L[(ledger: SQLite + event log)]
  V[(vault: Markdown rules and records)] --> T
  L --> T[triage: project, executor, hold?]
  T -->|ready| W[worker on the Pro pulls a brief]
  T -->|hand-off card| O
  T -->|needs the owner| O
  W -->|Claude Code / Codex, started locally| W
  W -->|report| L
  L -->|digest, labelled| M
```

## What each piece does

| File | Role |
|---|---|
| `relay/gate.py` | Forced-command entry for a restricted SSH key. Parses the request as arguments, never runs it. The principal comes from the key. Muse may `remember` (a proposal only), `submit` (optionally `--kind change|question|research`), `digest`, `status`, `inbox`, `ack`, `answer` (clarifications only). A worker may `worker-next`, `worker-report`. |
| `relay/engine.py` | Capture, triage, dispatch, collect, digest. Calls no model and no network. |
| `relay/route.py` | Deterministic project routing (rules settled in the M0 triage tests). |
| `relay/memory.py` | Vault of Markdown items plus a search index rebuilt from the files. Only `active` items steer or are shown to an executor; steering items always start `proposed` and only the owner activates them. |
| `relay/store.py` | SQLite ledger, hash-chained event log. |
| `relay/worker.py`, `relay/runner.py` | A worker on an agent-capable host pulls one task, runs the executor command from **its own** config, reports. Credential variables are removed from the executor's environment. When the worker's config names a repository for the task's project, the executor starts inside a throwaway copy of that repository's last commit (tracked text files only; links, media, archives and files over 1 MB are left out and listed in `RELAY_VIEW.txt`), so ignored files such as `.env` are never in view. |
| `relay/cli.py` | The owner's command line (everything, including approving, memory and pause). |

## How a request is decided

1. **Project**: an id or alias in the words; two projects named → ask; a project the submitter may not see → not
   filed, owner told.
2. **Executor**: a confirmed rule of the owner's → the kind the submitter stated (`submit --kind change|question|
   research`), through `kind_executors` in the project's config, else the top-level one → keyword routes in the
   config → the project's default. A kind with no executor configured falls back to the keyword routes and the
   default, and the triage event says so (`kind_note`); an unknown kind is refused. The kind is stored on the task
   (a ledger from before it gets the column added in place) and shown in `status` and the digest.
3. **May it start?** If the executor's tier is above what this submitter and project allow, or a rule says
   "ask first", it waits for the owner. Muse cannot answer that question.
4. **Session**: the last session id an executor reported for this project is handed to the next task for the
   same project and executor (`resume_session`).

## Memory

The vault is one Markdown file per item (`rule`, `preference`, `decision`, `fact`), scoped `global` or
`project:<id>`. An item is `proposed`, `active` or `retired`, and only `active` items are ever read.

| What | How |
|---|---|
| Into a brief | `owner_rules`: active rules and preferences in scope whose keywords appear in the request (no keywords = always). `memory`: up to five active items found by full-text search, each with its source. `recent`: the project's last three finished tasks, the request and the result both quoted |
| Routing | When nothing in the request names a project, an active global rule with keywords and `{"project": "<id>"}` as its effect decides, if it points at one project the submitter may see. Otherwise the question is asked as before |
| From the assistant | `remember --text "<the owner's words>" [--project id] [--kind …]` writes a proposal: verbatim, source `relayed:<assistant>`, no keywords, no effect, at most ten a day. The assistant has no verb that confirms |
| The owner | `mem-add`, `mem-list --status proposed`, `mem-show <id>`, `mem-confirm <id> [--keywords a,b] [--effect '{"project": "id"}']`, `mem-retire <id>`. The digest lists what is waiting |
| Trace | Each lease writes a `context_pack` event with the ids of the rules, items and earlier tasks that went into the brief |

Not here yet: expiry dates, superseding links, a sensitivity label, any model that extracts or merges items, and a
vendor session being resumed (the thread is carried by `recent` instead).

## Changing code

An executor whose worker config says `"mode": "write"` works in the same throwaway copy as a read-only one, with
edit tools and no shell. When it stops, the worker (`relay/workspace.py`), not the executor, decides what happened:

1. It compares the copy with what it wrote there, reading every file through handles that never follow a link.
   Links, anything under `.git`, oversized files and paths that collide with a committed item left out of the copy
   are refused and listed. Over 200 files or 5 MB changed: no branch.
2. It builds one commit on top of the copied commit in the repository's object store, through a temporary index
   and plumbing commands only, with hooks, filters, signing and the user's git config switched off, under a
   machine identity. Committed items that were left out of the copy (media, large files, links) are carried over
   unchanged.
3. It creates `relay/<task id>` and never moves an existing branch. The checkout's files, index, HEAD and current
   branch are not touched. Nothing is pushed or merged: that is the owner's step.
4. If the project has a `check` in the worker's config, it copies the new commit afresh and runs the check there
   inside the sandbox. A failure is compared with the same check on the base commit: only a failure the change
   caused fails the task, and the branch is kept either way.
5. If the executor's config names a reviewer (`review_by`) and the check did not fail, a second agent reads the
   change (`relay/review.py`): a clean read-only copy of the new commit, inside the sandbox, with the request,
   the owner's rules, the worker's observations, the executor's account and the diff on standard input. It must
   answer `VERDICT: approve` or `VERDICT: concerns` plus reasons. Approval raises the label to `reviewed`;
   concerns or an unclear answer leave it at `reported`; neither fails the task or changes the branch.
6. Its report starts with what it observed (branch, base, counts, diff size, anything refused, paths worth a
   second look such as CI or git settings, the check's result and the review's verdict), then the reviewer's
   reasons under their own heading, then the executor's own account, which nothing has checked.
7. With `"max_rounds"` over 1 in the executor's config (default 1), a change that breaks the check (it passes on
   the base commit) or draws `concerns` goes back to the executor: a fresh copy of the commit it made, the same
   brief, and a `feedback` list quoting the tail of the check's output and the reviewer's text as data, which
   the reviewer may have got wrong. Its next change becomes one more commit on top, then steps 4 and 5 run again,
   still compared with the original base. Nothing else triggers a round: not a check that already failed on the
   base, a check or review that did not run or was unclear, no change, refused or over-limit changes, or a failed
   executor. `relay/<task id>` is created in round 1 and only ever moved from the commit this task put there
   (`update-ref` compare-and-swap); if anyone else moved it, the round fails and the branch is left alone. The
   loop also stops at `rounds_budget_seconds` (default `timeout_seconds` × `max_rounds`) and, for a scheduled
   worker, at the daily limit, where every round counts as one run. The report adds `rounds: N of M`, a line per
   round and why it stopped; the check, the review, the label and the task's state describe the newest commit.

## Second reader for answers

A read-only executor may also have `"review_by"` in the worker's config. If it exits ok with a non-empty answer,
the same reviewer runs, confined and read-only, in a clean copy of the commit the executor read (an empty folder
if the worker has no folder for the project), with the request, the owner's rules and the answer quoted as data,
and is asked to check the answer's claims against the files and say what it did not check. `approve` raises the
label to `reviewed`; `concerns` or an unclear answer leave `reported`; neither fails the task, and there are no
further rounds. The report is the answer, then the verdict and reasons under the review heading; when the whole
would pass 2000 characters, the answer is cut (marked), never the verdict.

## Run it

```bash
cd m1 && python3 -m unittest discover -s tests      # 231 tests
./demo.sh python3                                   # one round trip in a throwaway folder
```

## What is real and what is not

| Part | State |
|---|---|
| Gate, ledger, routing, rules, digest, worker pull | Implemented; 350 tests pass on Python 3.12 and 3.9 |
| The same over real SSH with a forced-command key | Done on the author's two machines |
| Muse actually calling it | Done: it files, reads the digest, and a repeat delivery makes no second task |
| Starting Claude Code from the worker | Done. Read-only: no tools, or `Read,Grep,Glob` inside a copy of committed files. Write mode: `Read,Grep,Glob,Edit,Write` in the copy, no shell; what changed becomes the local branch `relay/<task id>` |
| Running or testing changed code | A project's `check` command runs against the new commit inside the macOS sandbox (`relay/confine.py`): clean copy, no network, nothing readable or writable outside it, never unconfined. Used for this repository only so far |
| Work the owner starts himself | Done: `deploy/claude-session-hook.py`, registered as a `SessionEnd` hook in the worker machine's user settings, sends `note` (project, session id, no text by default) when a session ends inside a configured project; the digest lists them under `elsewhere` |
| Where a project stands (D49) | Done, on for all of the author's own projects: `relay/progress.py`. A project with `"progress": true` in the worker's config has its Claude Code transcripts read when they go quiet (what was said only, patterns for secrets blanked); a model with no tools writes a card (goal, done, decided, waiting on the owner, next). `progress <project>` returns it with what relay did since; it is in every brief and, in short, in the digest |
| What lasts about a project (D52) | Done: `tools/import_history.py` reads all of a project's sessions once, worktrees included, and distils a few facts and decisions, written to a file to be read before `--apply`. `progress <project>` returns them as `memory_quoted`. A project with `"private_memory": true` gives the assistant only a count |
| An executor that needs the owner (D50) | Done: `relay/ask.py`. It stops with a question, options, a recommendation and background; the task waits; `answer <question> <number or other> --owner-words "…"` sends it on. At most two questions a task; an answer grants nothing; a write task's changes are dropped when it asks |
| Importing an agent's own memory | `tools/import_agent_memory.py` turns Claude Code's memory files into proposals, with a hold-back screen; nothing has been imported |
| Starting Codex from the worker as an executor | For research: inside the sandbox (`confine` and `output_file` on a read-only executor), port 443 only, with its web search; the brief on standard input, the answer read from a file. Research answers are not cross-reviewed |
| ChatGPT chats | Cannot be started or read by any program. Research goes to Codex on the same subscription instead. A project may live in ChatGPT (`home: chatgpt`): it is routable, its questions are answered from relay's memory alone, its changes become a `chatgpt` hand-off, and `excluded_executors` keeps it from the write executor. `tools/sync_chatgpt.py` keeps relay up to date from an inventory of the owner's ChatGPT (project names and memory-summary sections, read with his consent): new names become such projects, changed sections become confirmed facts that replace the old ones, work material is screened by a private pattern list and amounts are dropped, and a read that lost most projects is refused. A desktop-app scheduled task on the owner's laptop runs it weekly (Sundays 09:00): a read-only pass over ChatGPT in his browser, a dry run, then apply; it stops before applying on a refused plan, an unscreened work project or credential-like text. It runs only while that app is open and the laptop awake |
| Listing projects | `projects` (assistant and owner): the visible projects with title, aliases and home |
| Hearing about results | Whoever filed a task and the owner get a `result` message; a principal with `copy_results: true` also gets one for every task in a project it can see (`filed_by` says who filed it). Inbox entries carry the start of the request and of the summary as quoted data. Pull only: the assistant polls `digest` every half hour on its own timer, and is asked to report new results from each poll. With `reports_to_owner` set, messages are held in the quiet hours and `ack` needs `--told-owner` |
| A task whose kind nobody said (D53) | Done: with `"must_state_kind": true` on a principal, a `submit` without `--kind` whose words match no route is sent back, not filed, and the reply says how to choose. The owner, redos and repeat deliveries are not asked |
| The owner's verdict on a result | `feedback <task> accept\|redo --owner-words "…"` (assistant) or `relay feedback <task> accept\|redo --text "…"` (owner). `accept` is recorded. `redo` files a linked task on the same project, executor and kind; its brief carries the first request, every remark so far and the last result, and a write task continues on the earlier attempt's branch as a new branch (D48) |
| Result quality | `reported`: the executor's own claim. `reviewed`: a second agent read the change or the answer and raised no concerns (an opinion, not a test). `verified` is not produced yet. A check's result is stated separately, as the worker's observation |
| Starting Codex as the second reader | Done for write tasks and, with `review_by` on a read-only executor, for answers: `relay/review.py`, confined and read-only. Not an executor |
| Model-based triage | Not wired in. Routing is deterministic only |
| Worker on a timer | `--scheduled`: at most one task per start, no overlap, a required daily limit, a stop file. Run by launchd every 60 s on the Pro; fetches only while that machine is awake and logged in |
| The owner's own channel | `relay/notify.py`: a Telegram bot paired to one private chat, run on the control host inside `deploy/notify.sb` (port 443 and DNS only). Pushes results, decisions and memory proposals; buttons approve, reject, confirm or retire, each signed. Running on the control host since 2026-12-20, paired to the owner's chat; messages in Chinese. Verified from the phone: a result, a decision approved by button, a memory item confirmed by button. Since D43 it sends only records of what the assistant passed on as the owner's answer (`notify.push: audit`) |
| The assistant passing on the owner's answers | `answer … --owner-words` and `mem-decide … --owner-words` for a principal with `relay_owner_decisions`: the owner's words recorded, never above tier R2, never a memory item that steers, never outside the assistant's projects (D43). Tests only so far |
| Task kind | `submit --kind change|question|research` picks the executor through `kind_executors`; an owner's rule still wins, keyword routes are the fallback |
| Usage guard beyond the daily count, cloud sessions | Not in this skeleton |

## Deploying to the Air (not done; needs the owner's go-ahead)

1. A standard macOS account `relay` on the Air; the package, config, vault and database live in its home.
2. `host_role` set to `control` in its config, which refuses any locally run executor.
3. Two lines in `relay`'s `~/.ssh/authorized_keys`, each `restrict,command="/usr/bin/python3 -m relay.gate --principal <muse|worker> --config <path>"`.
4. A timer that runs `relay.cli tick` every minute (it only expires leases and issues hand-off cards).
5. On the Pro: a worker config naming the executor commands; `deploy/install-worker.sh <worker.json>` installs it as a per-user launchd agent (pause: `touch ~/relay-worker/state/STOP`).
