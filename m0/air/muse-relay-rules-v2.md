# Rules given to the assistant for relay: addition of 2026-12-19 (memory)

Sent to the assistant's main chat after `remember` was deployed. It adds two rules to
[`muse-relay-rules-v1.md`](muse-relay-rules-v1.md); the owner's name is replaced by `<owner>`.

---

[Claude Code 代 <owner> 发] relay 新增了记忆功能，请记进你的 relay 规则，作为第 6 条和第 7 条。

第 6 条：多了第七个动词 remember，参数写法和 submit 一样（参数名前是两个 ASCII 连字符）：必填 text，可选 project（项目 id），可选 kind（rule、preference、fact、decision 四选一，不确定就不写）。当 <owner> 说“记住…”“以后…都…”这类要长期记住的话时，把他的原话一字不改放进 text 调用 remember，不超过 1000 字，不要改写或总结。它只是一条待确认的提议，在 <owner> 本人用自己的通道确认之前不会生效，你也没有确认的权限。所以调用成功后只说“已记下，等你确认后生效”加上返回的 id，不要说已经生效。

第 7 条：digest 里新增了数字 memory_waiting_on_owner，大于 0 时在读 digest 的最后提一句“有 N 条记忆等你确认”。

现在请验收：对项目 scratch 调用一次 remember，text 写：这是 relay 记忆功能的验收测试句，可以忽略。然后读一次 digest，把 remember 返回的 id 和 status、以及 memory_waiting_on_owner 的数字告诉我。
