# allpath-relay

**One front door for your AI agents.** Say it once to your assistant; a small ledger you own routes it to the
right agent, remembers your rules, and reads the result back to you.

> **Status (2026-12-19): research and design finished; the walking skeleton runs on the author's own two
> machines. A request has gone the whole way once: filed by the voice assistant, routed by the ledger, answered
> by an unmodified Claude Code that was given no tools, and read back by the assistant with its label. No task
> that changes files has run, memory is empty, and a person still starts the worker by hand.** This repository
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

```mermaid
flowchart TB
  owner(["Owner"])

  subgraph entry["ENTRY POINT · vendor cloud · files, asks and reads back; never approves"]
    assistant["Voice / chat assistant"]
  end

  subgraph control["CONTROL PLANE · always-on machine · sandboxed, no network, runs no agent"]
    direction TB
    gate["SSH gate<br/>one restricted key per caller, fixed verbs"]
    triage["Triage and dispatch<br/>project · executor · action tier R0–R3 · hold?"]
    ledger[("Ledger<br/>SQLite, hash-chained event log")]
    vault[("Vault<br/>typed Markdown rules and records,<br/>full-text index")]
    gate --> triage
    triage <--> ledger
    vault -->|"rules and memory for the brief"| triage
  end

  subgraph exec["EXECUTION · a different machine · unmodified vendor clients"]
    direction TB
    worker["Worker<br/>pulls a brief, reports a result"]
    standin["Stand-in executor<br/>does nothing, proves the path"]
    claude["Claude Code"]
    codex["Codex CLI"]
    worker --> standin
    worker --> claude
    worker --> codex
  end

  subgraph manual["OWNER IN THE LOOP"]
    chat["Research chat<br/>hand-off card, pasted by the owner"]
    decide["Decisions and approvals<br/>on the owner's own channel"]
  end

  owner -->|"speaks"| assistant
  assistant -->|"submit · answer"| gate
  gate -->|"digest · status · inbox<br/>results labelled reported / reviewed / verified"| assistant
  assistant -->|"reads back"| owner
  worker -->|"worker-next, worker-report<br/>pull only, its own restricted key"| gate
  triage -->|"hand-off card"| chat
  triage -->|"tier R2–R3"| decide
  owner --- chat
  owner --- decide

  classDef planned stroke-dasharray: 5 5
  class codex,chat planned
```

Dashed boxes are designed and tested locally but have not yet been exercised on the author's machines. Claude
Code has run through it once, with every tool removed (a text answer only); see
[Verified and not verified](#verified-and-not-verified). Nothing reaches *into* the execution machine: the worker
pulls. Nothing the assistant says can approve an action: approvals travel on a channel only the owner holds.

Principles the design ended up with, most of them after two independent reviews rejected the first draft:

| Principle | What it means here |
|---|---|
| The control plane never runs an agent | It keeps the ledger, the rules and the queue. Tool-using agents and repository code run somewhere else. |
| The assistant files, asks and reads back; it never approves | A voice assistant in a vendor's cloud is a convenient entry point and a poor place to hold authority. |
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
| [`m1/`](m1/) | Milestone-1 walking skeleton: gate, ledger, triage, memory, worker. About 1,150 lines of Python, standard library only | 29 tests pass with stand-in executors; deployed on the author's always-on machine behind the gate in `m0/air/` |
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
| The spikes reproduce from their scripts | A coding agent that is allowed to do anything (read a repository, edit, run tests); only a no-tools text answer has run |
| The skeleton's 29 tests and its demo, on Python 3.9 and 3.12 | Memory in use: the vault is empty, so no rule or record has shaped a brief |
| One request end to end over real SSH: filed by the assistant with its restricted key (a repeat delivery made no second task), leased by a worker on another machine with a key that can do nothing else, answered by Claude Code with no tools, labelled *reported*, read back by the assistant as "reported, not checked" | The hand-off path with a real chat product; a second executor; the review layer; anything unattended (a person started the worker) |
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

**现在的状态：** 调研和设计完成；最小骨架已部署在作者自己的两台机器上，并跑通了一次完整往返：语音助手提交 → 账本分派 → 不带任何工具的 Claude Code 文字回答 → 助手按“已报告、未检查”读回。还没有跑过会改文件的任务，记忆是空的，执行端还要人手动启动。这个仓库目前是设计记录和几个小实验，不是可以直接安装的产品。
