# Rules given to the assistant for relay: addition of 2026-12-19 (task kind)

Typed into the assistant's main chat at 22:46; the owner's name is replaced by `<owner>`. As of 22:50 the
assistant had not answered and had made no call: the message may not have been delivered (see the project state).

---

[Claude Code 代 <owner> 发] relay 更新，请记进你的 relay 规则作为第 11 条：submit 多了可选参数 kind（参数名前是两个 ASCII 连字符），取值 change、question、research 三选一。<owner> 要改代码、改文档、修 bug 时带 change；问代码或项目里的事实时带 question；要上网查资料、做调研时带 research。判断不了就不带，不要猜，原话依然一字不改。效果：change 会走改代码、跑测试、Codex 复核这条线；question 的回答也会被 Codex 复核；research 交给会联网搜索的 Codex，结果带来源链接但没有交叉复核。读结果时提一下 kind。请验收：用新的 external-id muse-kind-1，对项目 scratch 带 kind research 提交这句原话：Python 3.11 正式发布是哪一天？给出处。提交后只回任务号和返回里的 executor、kind；等大约 2 分钟用 status 读结果给我。
