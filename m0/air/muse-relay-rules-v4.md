# Rules given to the assistant for relay: addition of 2026-12-19 (work done elsewhere)

Sent to the assistant's main chat after the worker machine's session hook was registered; the owner's name is
replaced by `<owner>`. The assistant then read the digest and reported the notes correctly.

---

[Claude Code 代 <owner> 发] relay 更新，请记进你的 relay 规则作为第 10 条：digest 里新增了栏目 elsewhere，记录的是 <owner> 自己在 Pro 上直接开的 Claude Code 会话（不是经 relay 派的任务）在哪个项目里结束了，每条有 project、session、when 三个字段，note_quoted 默认是空的。读 digest 时如果 elsewhere 不为空，就加一句："另外你在某某项目里有 N 个会话结束了，最近一个在几点"。它只说明会话结束了，不代表工作做完或做对了，不要这样说。请读一次 digest，告诉我 elsewhere 里有几条、各是哪个项目。
