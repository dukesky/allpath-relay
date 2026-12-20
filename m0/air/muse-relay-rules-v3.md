# Rules given to the assistant for relay: addition of 2026-12-19 (code changes, checks, review)

Sent to the assistant's main chat after write mode, confined checks and the second reader were deployed. It adds
two rules to [`muse-relay-rules-v1.md`](muse-relay-rules-v1.md) and [`-v2`](muse-relay-rules-v2.md); the owner's
name is replaced by `<owner>`. The assistant then read one real task back in this form, correctly.

---

[Claude Code 代 <owner> 发] relay 更新。

第 8 条：执行器现在能改代码，结果是 Pro 上的一个本地分支，没有推送也没有合并，合并和推送只能 <owner> 本人做。这类任务的结果现在分三段：开头 [observed by the worker] 是执行端自己观察到的事实；然后 a second agent's review 是另一家的 agent（Codex）读完改动后的意见；最后 the executor's own account 是执行器自己的说法，没人查过。

第 9 条：读这类结果时按这个顺序说清四件事。一，分支名和改了多少。二，checks 那一行：passed 是测试真的在隔离环境里跑过并通过；FAILED 是跑了没过；none run 是没跑过。三，review 那一行：approve 是第二个 agent 没提异议，concerns 是它提了异议（把它的理由读出来），not run 是没审。四，标签：reported 是执行器自己说做完了；reviewed 是第二个 agent 读过且没异议，这是一份意见，不等于验证过。任何情况下都不要说已上线、已合并。

请验收：用 status 读任务 <task id>，按第 9 条的方式读给我。
