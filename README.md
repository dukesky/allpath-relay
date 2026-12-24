# allpath-relay

**One front door for your AI agents.** Say it once to your assistant; a small ledger you own routes it to the
right agent, remembers your rules, and reads the result back to you.

> **Status (2026-12-19): research and design finished; the walking skeleton runs on the author's own two
> machines. A request has gone the whole way once: filed by the voice assistant, routed by the ledger, answered
> by an unmodified Claude Code that could at most read a copy of committed files, and read back by the assistant
> with its label. The worker now fetches tasks on a timer, with a daily limit and a stop file. Memory is wired in: a brief carries the owner's confirmed rules, matching records and the project's last few results, and the assistant can pass on things to remember that stay inert until the owner confirms them. The owner's first sixteen rules and facts are confirmed and reach every brief. An executor can now change code: it edits a throwaway copy, and the worker turns what changed into a new local branch, never touching the checkout and never pushing. For a project with a check command, the worker then runs it against the new commit inside a sandbox with no network; a change that breaks a check that passed before fails the task. A second agent from another vendor then reads the change in a read-only sandbox, and only its approval raises the label from *reported* to *reviewed*. When the check breaks or the reviewer raises concerns, the executor gets another round with that feedback, up to a set number of rounds, each counted against the daily limit. The assistant states whether a request is a change, a question or research; questions are cross-read the same way, research goes to the second vendor's agent with web search, and every one of the author's projects has a test or build check. Nothing is ever merged or pushed for the owner. The owner's own notification channel is built and installed but not yet switched on.** This repository
> is published as a design record and a set of small experiments, not as a product you can install.

中文简介见[本页末尾](#中文简介)，十分钟版的中文总结见 [EXECUTIVE_SUMMARY.md](EXECUTIVE_SUMMARY.md)。

## Why

If you use several AI products seriously, you end up as the message bus between them:

- **You are the bottleneck.** Every hand-off between an idea, a research chat and a coding agent goes through
  you, and so does every "is it done yet?".
- **Each product is a silo.** What one assistant knows about your project, the next one does not.
- **Flat-rate capacity goes unused.** A subscription you use at a fifth of its limit could be doing background
  work, if something safe decided what to run and when to stop.
- **Your memory is not yours.** Preferences and decisions live inside vendors' products, not in files you own.

The reference scenario: you describe a research idea to your assistant while out walking. By the time you are
home, it has been filed under the right project, an agent has worked on it, the result is labelled with how far
it was checked, and anything that needs your decision is waiting in one queue.

## What it is

A thin control plane, not an agent framework. The whole system in one picture:

![One request through four layers: the human, an assistant as entry point, a sandboxed control plane on an always-on machine, and execution on another machine](docs/architecture.svg)

How to read it:

- **Four layers, left to right.** The human; the entry point (an assistant in a vendor's cloud); the control
  plane (gate, triage, ledger, vault) on a machine that is always on; execution (a worker and the agents it
  starts) on a different machine.
- **The blue line is one request.** Steps 1 to 8 are listed under the picture with how each one is carried:
  voice or text at the ends, fixed commands over SSH with a restricted key in the middle, a local process
  between the worker and the agent.
- **Blue cards are the agents that do the work.** Everything else files, routes, records or reads back.
- **Red letters are where the human acts:** talking to the assistant; deciding and approving from a terminal
  with their own key, which never passes through the assistant; pasting a hand-off card into a research chat.
- **Dashed means designed but not yet run** on the author's machines. Claude Code has run through it read-only
  (text answers, at most from a copy of committed files; no edits, no commands); see [Verified and not verified](#verified-and-not-verified).

Principles the design ended up with, most of them after two independent reviews rejected the first draft:

| Principle | What it means here |
|---|---|
| The control plane never runs an agent | It keeps the ledger, the rules and the queue. Tool-using agents and repository code run somewhere else. |
| The assistant files, asks and reads back; it approves only what the owner said, within limits | A voice assistant in a vendor's cloud is a convenient entry point and a poor place to hold authority. It may pass on the owner's own words as his answer, recorded and never above a reversible tier; each such answer leaves a record on a channel it cannot write to. |
| Vendor agents stay unmodified | Work is done by the vendors' own clients, started the way their terms allow. No scraping, no reuse of consumer chat sessions, no working around usage limits. |
| Memory is files you own | Typed Markdown in git with a derived full-text index. A rule that steers behaviour stays inactive until the owner confirms it. |
| Say how far a result was checked | Every result is labelled *reported*, *reviewed* or *verified*. An agent saying "done" is only *reported*. |
| Fixed verbs over free-form access | Anything that reaches in from outside gets an SSH key bound to a short list of commands. |

## What is in this repository

| Path | What | State |
|---|---|---|
| [`docs/`](docs/) | Thirteen design documents: vision, research synthesis, architecture, memory, orchestration, resource management, self-improvement, integrations, security, evaluation, roadmap, critical review, decisions | Written, reviewed, revised |
| [`research/notes/`](research/notes/) | Seven research notes with references; each claim marked as fact, inference, assumption or to-verify | Written |
| [`research/reviews/design-review.md`](research/reviews/design-review.md) | An independent adversarial review of the first draft. Verdict: do not approve as written | Findings folded into `docs/CRITICAL_REVIEW.md` |
| [`prototype/`](prototype/) | Four feasibility spikes with their data, tests and results | Re-run, results recorded |
| [`m1/`](m1/) | Milestone-1 walking skeleton: gate, ledger, triage, memory, worker. About 3,750 lines of Python, standard library only | 345 tests pass; deployed on the author's always-on machine behind the gate in `m0/air/` |
| [`m0/`](m0/) | Preparation for hands-on tests: runbook, triage and review prompts, a read-only host check, a usage guard, instruction drafts for the assistant | Scripts tested; the twelve hands-on tests have not been run |
| [`m0/air/`](m0/air/) | A worked example of the fixed-verb pattern: a forced-command gate that limits an assistant's SSH key to a fixed list of commands, with a macOS sandbox around relay and around the two commands that start third-party code | In use on the author's machine |

## What the spikes found

Small experiments on synthetic data. Each `RESULTS.md` states its own limits; none of this is a benchmark.

- **Bilingual retrieval** ([`prototype/spike_memory_retrieval`](prototype/spike_memory_retrieval/RESULTS.md)).
  SQLite FTS5's default tokenizer cannot find most two-character Chinese words, and `trigram` finds none.
  Rewriting Han runs as overlapping bigrams gave recall@5 of 0.81 against 0.45 and 0.52 on a mixed
  Chinese/English corpus, with no extra dependency.
- **Does independent review catch what checks miss?**
  ([`prototype/spike_reviewer_catch`](prototype/spike_reviewer_catch/RESULTS.md)). On 24 small seeded cases,
  the cases' own automated checks rejected 1 of 16 defective artifacts; blind reviewers passed none of the 16
  and passed all 8 clean ones. This is a ceiling result: the cases are small and the reviewers are the same model
  family that wrote them.
- **Scheduling idle flat-rate capacity** ([`prototype/spike_scheduler_sim`](prototype/spike_scheduler_sim/RESULTS.md)).
  A toy simulation over 200 seeds. Its main use was negative: it contradicted the first scheduler design, which
  was then cut down to a simple admission rule.
- **Task kernel** ([`prototype/spike_kernel`](prototype/spike_kernel/RESULTS.md)). A state machine with an
  append-only event log and 76 invariant tests.

## Try the skeleton

Python 3.9 or later, nothing to install, no network and no model call:

```bash
cd m1 && python3 -m unittest discover -s tests
```

```bash
cd m1 && ./demo.sh
```

The demo runs one round trip in a throwaway folder with a stand-in executor: a confirmed rule changes where a
task is routed, a research request becomes a hand-off card, a request with no project gets a clarifying
question, and a command outside the allowed list is refused. See [`m1/README.md`](m1/README.md).

## Verified and not verified

| Verified | Not verified |
|---|---|
| The spikes reproduce from their scripts | A coding agent that may change anything (edit, run tests, open a pull request); so far it only answers in text, from nothing or from a read-only copy of committed files |
| The skeleton's 345 tests, on Python 3.9 and 3.12 (tests that need the sandbox skip themselves when the suite runs inside it) | Whether retrieval picks the right memory items once there are hundreds |
| The owner's sixteen confirmed items in use: a question asked in English came back in Chinese, as his first rule says, and the lease's record lists the ten global rules that went into the brief | A rule that changes routing or holds a task, on the real host (tests only) |
| A code change on the real path: a request routed to the write executor; the worker made branch `relay/<task>` whose only parent is the copied commit and whose diff was the one line asked for; the checkout's files, index, HEAD and current branch were unchanged; the report began with what the worker saw | Anything pushed or merged (deliberately the owner's step); a hostile executor (tests with stand-ins only) |
| A review on the real path: after the branch and a passing check, the Codex CLI read the change inside the sandbox (read-only copy, port 443 only) and answered `approve` with reasons; the result's label became `reviewed` and the review is recorded in the event log | How good the reviews are; a reviewer misled by text inside the diff; a loop that runs longer than two rounds on a real task |
| The loop on the real path: asked to stop a text helper lower-casing, round 1 broke a test (`checks: failed`); round 2, given the check's output, kept the change and moved the lower-casing to the one caller that needed it (`checks: passed`); the reviewer then raised `concerns` that this went beyond what was asked; the round limit of two stopped it, the label stayed `reported`, and both reasons reached the report | Whether a third round would have converged or drifted |
| A check on the real path, for this repository only: one change passed its 122 tests confined and was reported `checks: passed`; a change asked to break behaviour was reported `checks: FAILED … passes on the base commit`, the task failed and the branch was kept | Checks for projects that need installed dependencies or the network; the sandbox on the always-on host's older macOS; Codex or Claude Code running inside the sandbox as part of relay (measured by hand only, see `research/notes/08`) |
| Memory on the real path, with one self-test item (since retired): an answer that could only come from the vault item; a follow-up that could only be answered from the previous task's result; the item ids recorded with the lease | |
| One request end to end over real SSH: filed by the assistant with its restricted key (a repeat delivery made no second task), leased by a worker on another machine with a key that can do nothing else, answered by Claude Code with no tools, labelled *reported*, read back by the assistant as "reported, not checked". A second request was answered from a read-only copy of a repository's committed files, and the answer matched the file. With the worker on a one-minute timer, a request filed by the assistant was fetched and answered with no one starting anything, and the stop file halted fetching | The hand-off path with a real chat product; a second executor; the review layer; the timer over days (sleep, network loss, hitting the daily limit in real use) |
| Projects that live in ChatGPT: the owner's ChatGPT project list, read once at his request, registered with `home: chatgpt`; the assistant lists projects with `projects`; a question about one (named by a speech-to-text alias) was routed to it and answered from relay's memory alone, saying it could not see the ChatGPT conversations. `tools/sync_chatgpt.py` then brought relay up to date from a fresh read: unchanged projects left alone, work and finance sections screened out, amounts dropped, changed sections replaced; a second run planned nothing; adding a project went through on the real host and was reverted | The weekly unattended sync (a desktop-app scheduled task on the Pro, Sundays 09:00, created 2026-12-20; its first run has not happened yet); a change to such a project ending as a hand-off on the real host (tests only) |
| The owner's phone in the loop: a change filed through the assistant came back to a Telegram chat labelled `reviewed`; a publication above the automatic tier reached the phone as a decision, the owner pressed approve there and the task became a hand-off; a memory proposal was confirmed from the phone | Pushes over days; the bot after a network loss on the real host |
| The fixed-verb gate in `m0/air/`: its tests, and real use on one machine | The twelve hands-on integration tests in `m0/RUNBOOK.md` |
| Vendor capabilities as documented on the dates in the research notes | Whether those capabilities behave as documented when run unattended |

Vendor products change quickly. Treat every statement about a vendor in `research/` and `docs/` as true on the
date it was written and check it again before relying on it.

## What is not in this repository

Records specific to the author's own machines are kept out: host addresses, key fingerprints, permission
findings, an owner checklist, and a security review that describes one particular home server. A few documents
refer to those files by path (`private/…`, `m0/OWNER_CHECKLIST.md`, `research/reviews/security-review.md`,
`reference/…`); those links do not resolve here. The design-level conclusions of the security review are in
[`docs/SECURITY.md`](docs/SECURITY.md) and [`docs/CRITICAL_REVIEW.md`](docs/CRITICAL_REVIEW.md).

## How this was made

The documents, experiments and code were produced by an AI coding agent working as lead with sub-agents for
research, implementation and review, under the author's brief and decisions. The independent reviewers were not
shown the lead's own critique, and both rejected the first design; `docs/CRITICAL_REVIEW.md` lists what changed
and what was not adopted.

## Related

[AllPath](https://github.com/dukesky/allpath-trading-agent) is the self-hosted trading assistant this project
grew next to. relay is separate from it and does not touch it.

## License

[MIT](LICENSE)

## 中文简介

**allpath-relay 想解决的问题：** 同时用好几个 AI（语音助手、研究用的聊天、写代码的 agent）时，人变成了它们之间的传话筒。每一步都要本人转述、盯进度，各个产品互相不知道对方做了什么，订阅额度大部分闲着，偏好和决定也都存在厂商的产品里。

**做法：** 在自己一直开着的机器上放一个很薄的"任务账本"。对助手说一句话，它把原话交给账本；账本决定归到哪个项目、交给哪个 agent；agent 在另一台机器上执行，把结果写回来；助手再把结果读给你听。需要你拍板的事排在一个队列里。

**几条原则：** 账本所在的机器不运行任何 agent；助手只能转交、提问、回读，不能批准；厂商的 agent 原样使用，不绕过任何使用限制；记忆是自己手里的 Markdown 文件；每个结果都标明检查到了哪一步（已报告、已审阅、已验证）。

**现在的状态：** 调研和设计完成；最小骨架已部署在作者自己的两台机器上，并跑通了一次完整往返：语音助手提交 → 账本分派 → 不带任何工具的 Claude Code 文字回答 → 助手按“已报告、未检查”读回。执行端现在按定时器自动取任务，带每日上限和停用开关。记忆已经接进流程：任务说明会带上已确认的规则、相关记录和同一项目最近几次的结果；助手可以转交“要记住的话”，但在本人确认之前不起任何作用。本人的头十六条规则和事实已确认，并进入每个任务说明。执行器现在可以改代码：它只在一份用完即弃的副本里改，执行端把改动做成一个新的本地分支，不碰工作目录，也不推送。配置了检查命令的项目，执行端会在断网的沙箱里对新提交跑一遍检查；把原本通过的检查改坏了，任务就判失败，分支保留。之后由另一家厂商的 agent 在只读沙箱里审这次改动，只有它表示认可，标签才从“已报告”升为“已审查”。检查被改坏或审查提出异议时，执行器会带着这些反馈再改一轮，轮数有上限，每一轮都计入每日额度。助手提交时会注明是改代码、问问题还是调研；问答同样交叉复核，调研交给另一家能联网搜索的 agent；作者的每个项目都有测试或编译检查。合并和推送始终留给本人。本人专用的通知通道已经装好，还没开通。这个仓库目前是设计记录和几个小实验，不是可以直接安装的产品。
