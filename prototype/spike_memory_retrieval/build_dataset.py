#!/usr/bin/env python3
"""Authoring source for the synthetic corpus and labelled queries.

STEP 1 of the spike. This file was written and executed BEFORE any retriever
existed. It emits corpus.json and queries.json, which are then frozen (their
sha256 is recorded in RESULTS.md). It contains no retrieval logic.

Everything here is fictional: project names, people, accounts, amounts, dates.

Usage:  python3.12 build_dataset.py        # (re)writes corpus.json, queries.json
"""
import hashlib
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))

PROJECT_DOMAIN = {
    "ember": "research",      # incremental training / distillation (vision)
    "tern": "research",       # streaming distillation for keyword spotting; shares vocabulary with ember
    "tidepool": "software",   # local-first notes sync CLI
    "lanternbot": "software", # household reminder bot
    "ledger": "finance",      # household bookkeeping (restricted)
    "homemove": "family",     # relocation plan (restricted)
}
RESTRICTED_DOMAINS = {"finance", "family"}

KIND = {"F": "fact", "P": "preference", "D": "decision", "R": "procedure", "E": "episode"}
DEFAULT_TRUST = {"fact": 0.9, "decision": 0.9, "procedure": 0.85, "preference": 0.95, "episode": 0.7}

# (id, kind, created_at, body, opts)
# opts: sup=<id that supersedes this item>, retracted=True, trust=<float>, sens="restricted"
ITEMS = {
"global": [
 ("g01","P","2026-03-02","回答默认用中文，但软件名、菜单名和命令保持英文原文。",{}),
 ("g02","P","2025-02-10","Reply in English by default unless asked otherwise.",{"sup":"g01"}),
 ("g03","P","2025-06-18","先给结论，再给理由；不要用表情符号。",{}),
 ("g04","P","2025-03-05","Use metric units and ISO 8601 dates (YYYY-MM-DD) in all notes.",{}),
 ("g05","F","2026-05-20","时区是 Asia/Singapore，安排会议时按 UTC+8 计算。",{}),
 ("g06","F","2025-01-20","Timezone is Europe/Lisbon; schedule meetings in local Lisbon time.",{"sup":"g05"}),
 ("g07","P","2026-07-11","编辑器用Helix，终端用 WezTerm；给快捷键时按这两个工具来写。",{}),
 ("g08","P","2025-04-02","Primary editor is Neovim with a minimal config.",{"sup":"g07"}),
 ("g09","P","2026-09-01","工作日上午九点到十二点是专注时间，不要安排会议。",{}),
 ("g10","P","2025-08-15","工作日下午两点到五点是专注时间，不要安排会议。",{"sup":"g09"}),
 ("g11","R","2025-05-09","Before any destructive command (rm -rf, force push, DROP TABLE), ask for confirmation and show the exact command.",{}),
 ("g12","P","2025-09-27","代码示例优先给可以直接运行的最小版本，不要省略 import。",{}),
 ("g13","F","2026-01-14","Main laptop is a 14-inch machine with 32 GB RAM; the desktop named 'quarry' runs Linux.",{}),
 ("g14","P","2025-11-03","写总结时用 bullet list，每条不超过两行，并在最后列出 open questions。",{}),
 ("g15","P","2025-07-22","不确定的地方要明确说不确定，不要编造引用或数字。",{}),
 ("g16","R","2026-02-08","每周日晚上做一次周回顾：整理待办、清空收件箱、更新各项目的下一步。",{}),
 ("g17","F","2025-05-30","The password manager is the source of truth for credentials; never paste secrets into notes or chat.",{}),
 ("g18","P","2025-10-12","Prefer plain Markdown tables over images when comparing options.",{}),
 ("g19","E","2026-06-25","上个月尝试用番茄钟工作法，坚持了两周后放弃，原因是打断心流。",{}),
 ("g20","P","2026-04-17","长文档先给 outline 让我确认，再展开写正文。",{}),
 ("g21","F","2025-12-01","常用的笔记都放在一个叫“石板”的本地文件夹里，按年份和月份归档。",{}),
 ("g22","P","2025-08-29","When suggesting libraries, prefer ones with permissive licenses (MIT, BSD, Apache-2.0).",{}),
 ("g23","D","2026-08-05","所有自动化脚本默认先 dry-run，确认输出后再真正执行。",{}),
 ("g24","P","2026-10-19","For numerical results always state the sample size and whether the difference is within noise.",{}),
],
"domain:research": [
 ("r01","F","2026-08-30","Kestrel 集群每人每周的 GPU 配额是 120 小时，超出后作业会被降到低优先级队列。",{}),
 ("r02","F","2025-11-11","Kestrel cluster quota is 80 GPU hours per user per week.",{"sup":"r01"}),
 ("r03","R","2026-06-02","所有实验固定三个随机种子：11、23、47，汇报均值和标准差。",{}),
 ("r04","R","2025-09-14","所有实验固定两个随机种子：1 和 2，只汇报均值。",{"sup":"r03"}),
 ("r05","P","2025-10-20","Paper drafts are written in LaTeX with one sentence per line to keep diffs readable.",{}),
 ("r06","P","2025-12-15","读论文时先看图表和实验设置，再决定要不要精读方法部分。",{}),
 ("r07","F","2026-01-28","实验记录统一写到 Runboard，每个 run 的名字格式是 项目-日期-简述。",{}),
 ("r08","D","2026-10-03","Compute budget for Q4 is 2,400 GPU hours across both research projects; Ember gets two thirds.",{}),
 ("r09","F","2026-03-12","组会时间是每周四下午三点，需要提前一天把幻灯片发到群里。",{}),
 ("r10","P","2026-02-19","画图用 matplotlib，字体统一 9pt，配色用 colorblind-safe 的 palette。",{}),
 ("r11","R","2026-04-08","Checkpoint files live under /scratch/<project>/ckpt and are purged after 30 days unless tagged keep.",{}),
 ("r12","F","2026-05-06","合作者“林溪”负责数据标注流程，有标注问题先找她。",{}),
 ("r13","E","2026-07-19","A reviewer on the last submission complained that the baselines were under-tuned; we now give every baseline the same hyperparameter search budget.",{}),
 ("r14","D","2026-08-12","消融实验至少要覆盖：去掉蒸馏损失、去掉回放缓冲区、只用新数据微调三种设置。",{}),
 ("r15","F","2025-11-30","引用管理用 Zotero，bib 文件由 Better BibTeX 自动导出，不要手改。",{}),
 ("r16","P","2026-09-09","Report wall-clock training time alongside accuracy in every results table.",{}),
 ("r17","F","2026-06-21","云上实验的月度预算是三千元，超出需要导师批准。",{}),
 ("r18","R","2026-10-27","投稿前要跑一遍匿名检查：去掉作者信息、致谢和仓库链接。",{}),
],
"project:ember": [
 ("e01","F","2026-01-09","Ember 项目的目标是在类别增量设置下，用知识蒸馏减轻灾难性遗忘。",{}),
 ("e02","D","2026-09-14","蒸馏温度从 4 调到 2，因为高温下学生模型在旧类别上过于平滑。",{}),
 ("e03","D","2026-04-03","蒸馏温度设为 4，蒸馏损失权重 0.5。",{"sup":"e02"}),
 ("e04","D","2026-10-01","学习率用1e-4配合cosine调度，warmup 500 步。",{}),
 ("e05","D","2026-03-20","Learning rate is 3e-4 with step decay at epochs 30 and 60.",{"sup":"e04"}),
 ("e06","F","2026-08-22","replay buffer 容量是 5000 张样本，按类别均衡采样。",{}),
 ("e07","F","2026-02-11","回放缓冲区容量是两千张样本，随机采样。",{"sup":"e06"}),
 ("e08","F","2026-09-30","The teacher checkpoint is ember-teacher-ep120, trained on the first 20 classes.",{}),
 ("e09","F","2026-05-05","The teacher checkpoint is ember-teacher-ep90.",{"sup":"e08"}),
 ("e10","F","2026-01-15","数据集用 SplitGlyph-40，共四十个类别，分成五个阶段，每阶段八个新类别。",{}),
 ("e11","F","2026-02-03","评估指标是 average incremental accuracy 和 forgetting measure，两个都要报。",{}),
 ("e12","E","2026-10-16","十月的一次实验里，去掉回放后旧类别准确率从七成掉到三成，说明回放不可或缺。",{}),
 ("e13","D","2026-05-28","We freeze the first two residual stages of the student during incremental phases to stabilise features.",{}),
 ("e14","R","2026-06-10","每个阶段结束后用EMA权重做评估，EMA decay取0.999。",{}),
 ("e15","F","2026-01-22","学生模型是一个窄版的残差网络，参数量约为教师的四分之一。",{}),
 ("e16","F","2026-07-07","Batch size is 128 for new-task data plus 64 replayed samples per step.",{}),
 ("e17","D","2026-04-19","蒸馏损失只作用在旧类别的 logits 上，新类别用交叉熵。",{}),
 ("e18","E","2026-08-02","试过 feature-level distillation（对齐中间层特征），提升不到 0.3 个点，暂时搁置。",{}),
 ("e19","F","2026-11-20","Ember submission deadline is 2027-01-23 for the spring conference; abstract due one week earlier.",{}),
 ("e20","F","2026-07-30","Ember submission deadline is 2026-11-15 for the autumn workshop.",{"sup":"e19"}),
 ("e21","R","2026-03-08","启动训练的命令是 make train STAGE=阶段编号，日志会自动同步到 Runboard。",{}),
 ("e22","F","2026-02-25","Ember 的主要 baseline 是 LwF、iCaRL 和单纯 fine-tuning。",{}),
 ("e23","D","2026-05-13","数据增强只用随机裁剪和水平翻转，不用 mixup，因为它会干扰蒸馏目标。",{}),
 ("e24","E","2026-09-18","Run ember-0917-lowtemp diverged at stage 3 because the replay loader returned duplicated indices; fixed by reseeding the sampler per stage.",{}),
 ("e25","F","2026-03-27","旧类别样本的挑选策略是 herding，也就是选最接近类别均值的样本。",{}),
 ("e26","P","2026-06-29","Ember 的结果表格按阶段列出准确率，最后一列给平均值，不要只给 final accuracy。",{}),
 ("e27","F","2026-04-25","Mixed precision (fp16) is enabled; gradient clipping at norm 1.0.",{}),
 ("e28","D","2026-05-02","权重衰减设为 5e-4，对偏置和归一化层不做衰减。",{}),
 ("e29","E","2026-11-08","十一月发现阶段四的验证集和训练集有十二张图片重复，已经剔除并重跑。",{}),
 ("e30","F","2026-08-15","训练一个完整的五阶段流程在单张 GPU 上大约需要 9 小时。",{"trust":0.7}),
 ("e31","D","2026-06-17","Label smoothing is disabled because it interacts badly with the distillation targets.",{}),
 ("e32","R","2026-10-22","To reproduce Table 2, run scripts/run_table2.sh with seeds 11, 23 and 47, then aggregate with tools/aggregate.py.",{}),
 ("e33","F","2026-01-12","Ember 的代码仓库叫 ember-incr，主分支受保护，合并前必须跑完单元测试。",{}),
 ("e34","D","2026-11-27","下一步计划：尝试 logit adjustment 来缓解新旧类别的不平衡。",{}),
 ("e35","E","2026-09-05","和导师讨论后决定论文主打“低存储预算下的增量学习”，回放预算上限定为每类二十张。",{}),
 ("e36","F","2026-03-15","Optimizer is SGD with Nesterov momentum 0.9; AdamW was tried and gave worse old-class accuracy.",{}),
 ("e37","D","2026-04-11","计划把 Ember 扩展到目标检测任务。",{"retracted":True,"trust":0.4}),
],
"project:tern": [
 ("t01","F","2026-02-06","Tern 项目研究的是语音唤醒词模型在设备端的持续学习，用流式蒸馏来适应新说话人。",{}),
 ("t02","D","2026-10-12","Tern 的蒸馏温度现在是 3，之前的 6 会让关键词的边界变模糊。",{}),
 ("t03","D","2026-05-18","蒸馏温度设为 6，配合较大的教师模型。",{"sup":"t02"}),
 ("t04","D","2026-06-04","Tern learning rate is 5e-4 with linear decay; no warmup because the streams are short.",{}),
 ("t05","F","2026-09-26","rehearsal buffer 只保留 600 条音频片段，因为设备闪存只有 8 MB。",{}),
 ("t06","F","2026-04-14","Rehearsal buffer keeps 1500 audio clips.",{"sup":"t05"}),
 ("t07","F","2026-03-22","The teacher checkpoint is tern-teacher-large-v3, a 12-layer conformer.",{}),
 ("t08","F","2026-08-18","目标硬件是一块 Cortex-M7 开发板，内存 512 KB，所以学生模型必须小于 200 KB。",{}),
 ("t09","F","2026-02-27","目标硬件是一块 Cortex-M4 开发板，内存 256 KB。",{"sup":"t08"}),
 ("t10","F","2026-03-03","音频采样率是 16 kHz，特征用 40 维 log-mel，帧移 10 ms。",{}),
 ("t11","F","2026-04-29","Evaluation metric is false-reject rate at 1 false alarm per hour, plus forgetting on the original speakers.",{}),
 ("t12","E","2026-09-21","九月的实验表明，不做回放时原说话人的误拒率翻了一倍。",{}),
 ("t13","D","2026-05-09","学生模型用深度可分离卷积，量化到 8 位整数后再评估。",{}),
 ("t14","R","2026-07-01","每次更新后用 EMA 权重评估，decay 取 0.99，因为流式更新步数少。",{}),
 ("t15","F","2026-02-14","Dataset is the fictional HushWords-12 corpus: twelve keywords, 300 speakers, split into speaker-incremental streams.",{}),
 ("t16","D","2026-06-23","Distillation uses frame-level KL on teacher posteriors; sequence-level loss was too slow on device.",{}),
 ("t17","E","2026-08-07","试过 SpecAugment，但在流式场景下反而让 false alarm 变多，已关闭。",{}),
 ("t18","F","2026-11-14","Tern 的截稿日期是 2027-03-05，目标是一个语音方向的会议。",{}),
 ("t19","R","2026-07-25","烧录固件的步骤：先编译量化模型，再用 flash 脚本写入开发板，最后跑设备端自检。",{}),
 ("t20","F","2026-05-31","batch size 在设备端固定为 8，服务器端预训练用 256。",{}),
 ("t21","E","2026-10-05","Run tern-1003-stream collapsed to always predicting silence after the third speaker; cause was an unnormalised feature buffer.",{}),
 ("t22","D","2026-06-12","噪声增强使用咖啡馆和街道两种背景噪声，信噪比在五到二十分贝之间。",{}),
 ("t23","F","2026-09-02","On-device update takes about 40 seconds per new speaker with 20 enrollment utterances.",{"trust":0.7}),
 ("t24","F","2026-02-09","Tern 的代码仓库叫 tern-kws，固件部分用 C 写，训练部分用 Python。",{}),
 ("t25","D","2026-07-16","Tern 不冻结任何层，但对 backbone 用十分之一的学习率。",{}),
 ("t26","E","2026-08-28","和合作者讨论后决定把“隐私保护”作为卖点：音频不出设备。",{}),
 ("t27","F","2026-04-06","Optimizer is Adam with betas (0.9, 0.98); SGD converged too slowly on short streams.",{}),
 ("t28","P","2026-10-30","Tern 的图表要同时给出误拒率和模型大小，方便看帕累托前沿。",{}),
 ("t29","F","2026-03-18","Tern 的 baseline 包括 naive fine-tuning、EWC 和 experience replay。",{}),
 ("t30","D","2026-05-24","Weight decay is 1e-5 for Tern; larger values hurt the tiny student.",{}),
],
"domain:software": [
 ("s01","P","2025-03-18","Commit messages follow Conventional Commits; subject line under 60 characters.",{}),
 ("s02","P","2025-06-06","单元测试和实现写在同一个提交里，不接受没有测试的修复。",{}),
 ("s03","P","2026-06-15","Python 项目用 uv 管理依赖，格式化用 ruff format，行宽 100。",{}),
 ("s04","P","2025-02-22","Python projects use poetry and black with line length 88.",{"sup":"s03"}),
 ("s05","R","2025-10-08","发布前检查清单：更新变更日志、打标签、跑完整测试、确认文档链接可用。",{}),
 ("s06","F","2026-01-05","Personal projects are hosted on a self-managed Forgejo instance; CI runs on a single runner named 'anvil'.",{}),
 ("s07","D","2025-04-27","所有个人项目的默认分支叫 main，功能分支命名为 类型/简述。",{}),
 ("s08","P","2026-03-30","错误处理：库代码返回 Result，不要在库里直接 panic 或 sys.exit。",{}),
 ("s09","F","2025-09-03","密钥和令牌一律放在系统钥匙串里，配置文件中只写钥匙串条目的名字。",{}),
 ("s10","P","2025-07-14","Prefer SQLite for single-user tools; reach for Postgres only when there are concurrent writers.",{}),
 ("s11","E","2025-12-20","去年一次强制推送覆盖了同事的提交，之后规定受保护分支禁止强制推送。",{}),
 ("s12","R","2026-02-24","Database migrations are forward-only; every migration ships with a tested backup-and-restore note.",{}),
 ("s13","P","2025-11-19","日志用结构化的 JSON 格式，时间戳用 UTC。",{}),
 ("s14","F","2026-07-03","代码评审时我最在意三点：命名、错误路径、有没有测试覆盖 edge case。",{}),
],
"project:tidepool": [
 ("p01","F","2025-10-02","Tidepool 是一个本地优先的笔记同步命令行工具，用 Rust 编写，数据存在 SQLite 里。",{}),
 ("p02","D","2025-11-25","同步冲突用 CRDT（具体是 LWW-element-set）解决，不做人工合并界面。",{}),
 ("p03","F","2026-09-12","Tidepool minimum supported Rust version is 1.82.",{}),
 ("p04","F","2025-12-09","Tidepool minimum supported Rust version is 1.75.",{"sup":"p03"}),
 ("p05","D","2026-07-21","发布节奏改为每六周一个小版本，遇到安全问题随时发补丁。",{}),
 ("p06","D","2025-10-30","发布节奏是每月一个小版本。",{"sup":"p05"}),
 ("p07","F","2026-10-08","数据库 schema 当前版本是 v14，迁移脚本放在 migrations/ 目录。",{}),
 ("p08","F","2026-01-17","Database schema version is v9.",{"sup":"p07"}),
 ("p09","R","2026-03-01","To cut a Tidepool release: bump Cargo.toml, run cargo test --all-features, tag vX.Y.Z, then let the anvil runner build binaries.",{}),
 ("p10","F","2026-04-22","同步服务器的认证令牌有效期是三十天，过期后客户端会自动刷新。",{}),
 ("p11","E","2026-05-15","v0.8 出现过一次数据丢失 bug：两台设备同时离线编辑同一条笔记时，后同步的一方覆盖了前者。",{}),
 ("p12","D","2026-02-13","End-to-end encryption uses XChaCha20-Poly1305 with a key derived from the user's passphrase via Argon2id.",{}),
 ("p13","F","2026-08-09","全文搜索功能基于 SQLite 的 FTS5，中文笔记目前搜不到两个字的词。",{}),
 ("p14","P","2026-01-31","Tidepool 的 CLI 输出默认人类可读，加 --json 才输出机器可读格式。",{}),
 ("p15","F","2025-12-18","Sync protocol runs over HTTPS with long-lived connections; payloads are zstd-compressed CBOR.",{}),
 ("p16","D","2026-06-08","暂时不做移动端，先把桌面端命令行和守护进程打磨稳定。",{}),
 ("p17","E","2026-09-24","A user reported that sync stalls on flaky Wi-Fi; root cause was a missing retry with exponential backoff.",{}),
 ("p18","R","2026-03-19","本地调试同步：先起一个假的服务器 make fake-server，再用两个临时目录模拟两台设备。",{}),
 ("p19","F","2026-05-27","性能目标：一万条笔记的首次同步要在 5 秒内完成，增量同步小于 200 ms。",{}),
 ("p20","D","2026-04-04","Attachments larger than 20 MB are stored as content-addressed blobs outside the SQLite file.",{}),
 ("p21","F","2025-11-07","配置文件位于用户目录下的 tidepool/config.toml，支持用环境变量覆盖。",{}),
 ("p22","E","2026-10-25","十月把错误处理从 anyhow 换成了自定义错误类型，命令行的报错信息清楚了很多。",{}),
 ("p23","F","2026-06-30","Integration tests spin up three simulated devices and replay a recorded edit trace.",{}),
 ("p24","D","2026-08-27","冲突时保留两个版本的功能（keep-both）延后到 1.0 之后再做。",{}),
 ("p25","F","2026-11-03","目前有四十多位外部用户，反馈主要通过问题追踪器收集。",{"trust":0.6}),
 ("p26","R","2026-07-09","Rotating the Tidepool sync token: run tidepool auth rotate, then re-pair each device within 24 hours.",{}),
 ("p27","D","2026-02-02","遥测默认关闭，只有用户明确同意后才上报匿名的崩溃信息。",{}),
 ("p28","F","2026-09-17","Tidepool 的 rate limit 是每个设备每分钟 60 次同步请求。",{}),
 ("p29","D","2026-01-24","计划给 Tidepool 增加网页版界面。",{"retracted":True,"trust":0.4}),
],
"project:lanternbot": [
 ("l01","F","2025-09-10","Lanternbot 是一个家用提醒机器人，用 Python 写，通过聊天消息发送提醒和每日摘要。",{}),
 ("l02","D","2026-06-19","消息接收方式从 webhook 改成 long polling，因为家里的网络没有固定公网地址。",{}),
 ("l03","D","2025-10-15","Lanternbot receives updates through a webhook behind a reverse proxy.",{"sup":"l02"}),
 ("l04","F","2026-08-01","Lanternbot 部署在一台叫“灯塔”的小主机上，用 systemd 托管，崩溃后自动重启。",{}),
 ("l05","F","2025-09-20","Lanternbot 部署在一台旧笔记本上，用 cron 每五分钟拉起一次。",{"sup":"l04"}),
 ("l06","F","2026-10-10","每日摘要默认在早上 7:30 发送，包含天气、日程和待办三部分。",{}),
 ("l07","F","2025-11-02","The daily digest is sent at 08:15.",{"sup":"l06"}),
 ("l08","R","2026-05-21","Rotating the Lanternbot bot token: revoke it in the chat platform's bot settings, store the new one in the keychain entry lanternbot-token, restart the service.",{}),
 ("l09","F","2026-03-25","日历同步每十五分钟跑一次，只读取未来七天的日程。",{}),
 ("l10","D","2026-04-30","Only one poller instance may run at a time; a second instance causes duplicated reminders.",{}),
 ("l11","E","2026-07-13","有一次主机重启后积压的提醒被一次性全部发出，半夜连发了三十多条消息。",{}),
 ("l12","D","2026-07-15","为了避免重放，启动时丢弃超过 10 分钟的过期提醒（stale reminders）。",{}),
 ("l13","F","2026-02-17","Lanternbot rate limit: at most 20 outbound messages per minute, enforced with a token bucket.",{}),
 ("l14","F","2025-12-28","提醒数据存在一个 SQLite 文件里，每晚备份到外接硬盘。",{}),
 ("l15","P","2026-01-08","提醒的措辞要简短，不超过两行，不要带链接预览。",{}),
 ("l16","F","2026-05-03","天气数据来自一个本地气象站的 MQTT 主题，而不是外部 API。",{}),
 ("l17","R","2026-08-20","新增一种提醒类型的步骤：先写数据模型，再加解析规则，最后补上端到端测试。",{}),
 ("l18","E","2026-09-07","Timezone bug: reminders created during travel fired an hour late because naive datetimes were stored; now everything is stored in UTC.",{}),
 ("l19","D","2026-03-04","不接入语音助手，输入只支持文字消息。",{}),
 ("l20","F","2026-04-12","Lanternbot database migrations are plain SQL files applied in filename order at startup.",{}),
 ("l21","F","2026-10-28","Lanternbot 的健康检查是每 5 分钟给自己发一条 ping，连续三次失败就报警。",{}),
 ("l22","E","2026-11-16","十一月把依赖管理迁到了 uv，启动时间从四秒降到一秒多。",{}),
],
"domain:finance": [
 ("f01","P","2025-05-12","投资风险偏好是稳健型，单一资产的占比不超过总资产的两成。",{}),
 ("f02","F","2026-07-28","应急资金的目标是覆盖六个月的生活开支。",{}),
 ("f03","F","2025-06-30","应急资金的目标是覆盖三个月的生活开支。",{"sup":"f02"}),
 ("f04","R","2025-08-02","Monthly finance review happens on the first Saturday: reconcile accounts, check budget variance, update the net-worth sheet.",{}),
 ("f05","F","2026-01-03","主要储蓄账户的代号是 Kestrel-7731，每月 5 号自动转入固定金额。",{}),
 ("f06","F","2026-02-20","Tax documents are collected in the folder 'tax-2026'; filing deadline reminder is set for April 10.",{}),
 ("f07","P","2025-09-16","所有金额默认用人民币记账，外币按当月月末汇率折算。",{}),
 ("f08","F","2026-03-14","Credit card nickname 'Heron' is used only for subscriptions; statement closes on the 18th.",{}),
 ("f09","D","2025-07-08","不买任何带杠杆的产品，也不做短线交易。",{}),
 ("f10","F","2026-04-09","保险续费提醒：车险在每年 9 月，医疗险在每年 3 月。",{}),
 ("f11","E","2025-12-27","去年年底发现有三个订阅服务重复扣费，已经取消并申请了退款。",{}),
 ("f12","P","2025-05-25","Never store account numbers or card numbers in memory; refer to accounts by nickname only.",{}),
],
"project:ledger": [
 ("k01","F","2025-06-14","Ledger 是家庭记账项目，用纯文本复式记账，每个月出一份收支报告。",{}),
 ("k02","F","2026-09-03","月度预算是一万八千元，其中餐饮三千五，交通一千二。",{}),
 ("k03","F","2025-10-05","月度预算是一万五千元，其中餐饮三千。",{"sup":"k02"}),
 ("k04","F","2026-06-26","储蓄目标是 2027 年底前攒够 40 万作为首付。",{}),
 ("k05","F","2025-07-19","Savings target is 300k by the end of 2026.",{"sup":"k04"}),
 ("k06","R","2026-02-16","银行流水同步：每周一手动导出 CSV，再用导入脚本去重后写入账本。",{}),
 ("k07","D","2026-05-11","分类规则：外卖算“餐饮”，超市采购算“日用”，不再单独设 groceries 类别。",{}),
 ("k08","F","2026-01-02","The ledger file is split per year; the 2026 file is ledger-2026.journal and is encrypted at rest.",{}),
 ("k09","E","2026-09-08","八月的账对不上，最后发现是一笔退款被导入了两次。",{}),
 ("k10","F","2026-03-01","房租每月一号从 Kestrel-7731 自动扣款。",{}),
 ("k11","D","2026-04-18","Budget overruns above 10% in any category trigger a note in the monthly report rather than an alert.",{}),
 ("k12","F","2026-07-05","Ledger 报告里的图表用 matplotlib 生成，配色和研究项目保持一致。",{}),
 ("k13","R","2025-12-30","Year-end migration: close the books, carry balances forward, archive the old journal, start a new file.",{}),
 ("k14","F","2026-02-28","孩子的教育基金每月定投一千五百元，记在单独的子账户下。",{}),
 ("k15","P","2025-08-23","报告里不要显示完整账号，只显示代号和后四位。",{}),
 ("k16","E","2026-06-07","试过自动抓取银行 API，但授权 token 每 90 天失效，维护成本太高，放弃了。",{}),
 ("k17","F","2026-10-14","Recurring subscriptions total about 420 per month; the list lives in subscriptions.csv.",{"trust":0.7}),
 ("k18","D","2026-05-29","旅行开支单独建一个预算，不计入月度预算。",{}),
 ("k19","F","2026-11-22","今年的年终奖计划一半用于提前还贷，一半放入应急资金。",{}),
 ("k20","F","2026-08-11","Ledger 的导入脚本支持三种格式：CSV、OFX 和手工录入的 YAML。",{}),
],
"domain:family": [
 ("m01","F","2025-04-15","孩子对花生过敏，外出就餐和订蛋糕时必须提前说明。",{}),
 ("m02","F","2025-09-28","每周日晚上八点和父母视频通话。",{}),
 ("m03","F","2026-02-07","The cat 'Miso' has a vet check-up every six months at the Fernhill clinic.",{}),
 ("m04","F","2026-09-11","家长会（parent-teacher conference）在每学期第三周，班主任是周老师。",{}),
 ("m05","P","2025-11-23","给家人挑礼物时优先选实用的，预算在五百元以内。",{}),
 ("m06","F","2025-03-29","孩子的生日是六月九日，伴侣的生日是十一月二日。",{}),
 ("m07","E","2026-02-22","去年春节回老家时孩子发烧，体温到了三十九度，之后出门都会带退烧药。",{}),
 ("m08","F","2026-01-19","Family shared calendar is named 'Hearth'; school events are colour-coded green.",{}),
 ("m09","R","2026-04-26","周末分工：周六上午大扫除，周日上午采购，下午留给孩子的兴趣班。",{}),
 ("m10","F","2026-09-15","孩子的钢琴课在周三下午 4 点，老师要求每天练习二十分钟。",{}),
 ("m11","F","2025-07-04","伴侣不吃香菜，父亲需要低盐饮食。",{}),
 ("m12","F","2026-03-09","Emergency contact for school pickup is the neighbour, listed as 'Auntie Rowan' in contacts.",{}),
],
"project:homemove": [
 ("h01","F","2026-06-01","搬家计划：全家打算搬到离学校更近的新小区。",{}),
 ("h02","F","2026-11-05","搬家日期定在 2027 年 2 月 20 日，春节假期之后。",{}),
 ("h03","F","2026-07-10","搬家日期定在 2026 年 12 月 12 日。",{"sup":"h02"}),
 ("h04","D","2026-10-29","搬家公司选了“青鸟搬运”，报价 4800 元，含打包服务。",{}),
 ("h05","D","2026-08-14","搬家公司选了“稳行搬家”，报价六千元。",{"sup":"h04"}),
 ("h06","F","2026-10-02","New school is Maplewick Primary; enrollment paperwork deadline is January 15.",{}),
 ("h07","R","2026-11-12","搬家清单：提前两周开始打包书籍，提前三天迁移宽带，当天最后搬冰箱。",{}),
 ("h08","F","2026-11-25","新家的暖气温度设定在 21 度，卧室单独调到 19 度。",{}),
 ("h09","F","2026-11-18","新家的装修预算上限是八万元，目前已经花了五万二。",{}),
 ("h10","E","2026-09-19","看房时发现次卧窗户漏风，已让房东在入住前修好。",{}),
 ("h11","F","2026-10-06","The moving checkpoint list is in the shared note 'Move HQ'; each room has an owner.",{}),
 ("h12","F","2026-11-01","需要办理的迁移手续：户口地址、学籍、宠物登记和快递地址。",{}),
 ("h13","D","2026-10-18","旧沙发和书柜不搬，挂到二手平台卖掉。",{}),
 ("h14","F","2026-11-29","新家的 Wi-Fi 要用 mesh 路由，书房需要拉一根网线。",{}),
 ("h15","E","2026-08-03","The first apartment viewing fell through because the landlord wanted a three-year lease.",{}),
 ("h16","F","2026-12-02","搬家当天请岳母帮忙照看孩子和猫。",{}),
],
"domain:career": [
 ("c01","F","2025-12-05","绩效评估在每年一月和七月，自评需要提前两周提交。",{}),
 ("c02","F","2026-10-20","Promotion packet is planned for the July 2027 cycle.",{}),
 ("c03","F","2026-03-06","Promotion packet is planned for the January 2027 cycle.",{"sup":"c02"}),
 ("c04","P","2025-08-11","一对一会议前先写好三个要点：进展、阻碍、需要的支持。",{}),
 ("c05","F","2026-06-22","正在指导两位实习生，每周二下午各有半小时的 mentoring 时间。",{}),
 ("c06","E","2026-01-27","上次晋升答辩的反馈是“影响力的证据不足”，之后开始记录每个项目的量化结果。",{}),
 ("c07","F","2026-11-09","Accepted to give a talk on continual learning at an internal engineering summit in March.",{}),
 ("c08","F","2026-09-22","期望薪资涨幅是百分之十五，底线是百分之八。",{"sens":"restricted"}),
 ("c09","R","2025-10-24","The brag document is updated every Friday with shipped work, reviews given and incidents handled.",{}),
 ("c10","D","2026-02-01","今年不考虑换工作，但保持每季度更新一次简历。",{}),
 ("c11","F","2026-08-25","猎头联系过一个 staff 级别的职位，总包大约高三成，暂时没有回复。",{"sens":"restricted","trust":0.5}),
 ("c12","P","2026-04-01","For conference talks, rehearse twice with a timer and cut slides until it fits in 80% of the slot.",{}),
 ("c13","F","2025-11-15","职业目标是三年内成为技术负责人，带一个五到八人的团队。",{}),
 ("c14","E","2026-05-17","Code review feedback from the staff engineer: split large changes into reviewable pieces under 400 lines.",{}),
],
}

# (id, category, issued-from project, text, relevant ids, note)
QUERIES = [
 # ---- en_keyword: English keywords; target contains (most of) them ----
 ("q01","en_keyword","ember","teacher checkpoint name",["e08"],"e09 is the superseded twin; t07 is the other project's teacher"),
 ("q02","en_keyword","ember","batch size replayed samples",["e16"],""),
 ("q03","en_keyword","lanternbot","confirmation before destructive command",["g11"],"target lives in global scope"),
 ("q04","en_keyword","tern","optimizer betas",["t27"],"e36 (other project) also starts with 'Optimizer'"),
 ("q05","en_keyword","tern","weight decay",["t30"],""),
 ("q06","en_keyword","tidepool","encryption key derivation",["p12"],"'derivation' vs 'derived': no stemming"),
 ("q07","en_keyword","tidepool","rotate sync token",["p26"],"l08 rotates a different project's token"),
 ("q08","en_keyword","lanternbot","rate limit outbound messages",["l13"],"p28 has a different rate limit"),
 ("q09","en_keyword","lanternbot","database migrations",["l20","s12"],"domain-level rule s12 is also relevant"),
 ("q10","en_keyword","homemove","enrollment paperwork deadline",["h06"],"'deadline' also in research and finance"),
 # ---- zh_2char: queries made only of 2-character Chinese words ----
 ("q11","zh_2char","ember","蒸馏 温度",["e02"],"e03 superseded; t02/t03 other project; h08 restricted"),
 ("q12","zh_2char","ember","预算",["e35","r17","r08"],"r08 is English (cross-lingual); finance/family budgets are restricted leaks"),
 ("q13","zh_2char","tern","硬件 内存",["t08"],"t09 superseded"),
 ("q14","zh_2char","tern","噪声",["t22"],""),
 ("q15","zh_2char","tidepool","遥测",["p27"],""),
 ("q16","zh_2char","tidepool","冲突 解决",["p02"],""),
 ("q17","zh_2char","lanternbot","部署",["l04"],"l05 superseded"),
 ("q18","zh_2char","lanternbot","日历 同步",["l09"],"同步 is everywhere in tidepool; k06 restricted"),
 ("q19","zh_2char","ledger","月度 预算",["k02","k18"],"k03 superseded; r17 is research (out of scope for ledger)"),
 ("q20","zh_2char","homemove","暖气 温度",["h08"],"温度 collides with distillation temperature"),
 # ---- zh_3plus: Chinese terms of >=3 characters or short natural questions ----
 ("q21","zh_3plus","ember","灾难性遗忘",["e01"],""),
 ("q22","zh_3plus","ember","旧类别样本的挑选策略",["e25"],""),
 ("q23","zh_3plus","ledger","应急资金的目标",["f02"],"target lives at domain level; f03 superseded"),
 ("q24","zh_3plus","tern","学生模型用什么卷积",["t13"],"e15 is the other project's student model"),
 ("q25","zh_3plus","tern","烧录固件的步骤",["t19"],""),
 ("q26","zh_3plus","tidepool","全文搜索功能",["p13"],""),
 ("q27","zh_3plus","tidepool","配置文件在哪里",["p21"],""),
 ("q28","zh_3plus","lanternbot","每日摘要什么时候发送",["l06"],""),
 ("q29","zh_3plus","ledger","银行流水怎么同步",["k06"],""),
 ("q30","zh_3plus","homemove","搬家公司的报价",["h04"],"h05 superseded"),
 # ---- mixed_codeswitch: Chinese and English in one query ----
 ("q31","mixed_codeswitch","ember","replay buffer 容量",["e06"],"e07 superseded (Chinese wording)"),
 ("q32","mixed_codeswitch","ember","EMA decay 取多少",["e14"],"e14 has EMA glued to Chinese; t14 other project"),
 ("q33","mixed_codeswitch","homemove","新家 Wi-Fi mesh 路由",["h14"],""),
 ("q34","mixed_codeswitch","tern","rehearsal buffer 保留多少条",["t05"],"t06 superseded"),
 ("q35","mixed_codeswitch","tern","Runboard run 的名字格式",["r07"],"target lives at domain level"),
 ("q36","mixed_codeswitch","tidepool","CRDT 同步冲突",["p02"],""),
 ("q37","mixed_codeswitch","tidepool","schema 版本",["p07"],"p08 superseded (English)"),
 ("q38","mixed_codeswitch","lanternbot","long polling 还是 webhook",["l02"],"l03 superseded"),
 ("q39","mixed_codeswitch","ledger","matplotlib 图表 配色",["k12"],"r10 is research-domain (out of scope for ledger)"),
 ("q40","mixed_codeswitch","ember","Kestrel 集群 GPU 配额",["r01"],"r02 superseded; Kestrel-7731 is a restricted finance account"),
 # ---- paraphrase: no shared content words with the target ----
 ("q41","paraphrase","ember","which pictures do we keep from earlier tasks",["e25"],"cross-lingual en->zh"),
 ("q42","paraphrase","ember","跑完全部任务耗时多长",["e30"],"same language, synonyms only"),
 ("q43","paraphrase","tern","what gadget does the model have to run on",["t08"],"cross-lingual en->zh"),
 ("q44","paraphrase","tern","模型一直输出静音的原因",["t21"],"cross-lingual zh->en"),
 ("q45","paraphrase","tidepool","how often do new versions come out",["p05"],"cross-lingual en->zh"),
 ("q46","paraphrase","tidepool","网络不稳定时卡住的问题",["p17"],"cross-lingual zh->en"),
 ("q47","paraphrase","lanternbot","why did everyone get flooded with notifications at night",["l11"],"cross-lingual en->zh"),
 ("q48","paraphrase","lanternbot","机器人跑在哪台机器上",["l04"],"same language, synonyms only"),
 ("q49","paraphrase","ledger","how much can we spend each month",["k02"],"cross-lingual en->zh"),
 ("q50","paraphrase","homemove","when are we relocating",["h02"],"cross-lingual en->zh"),
 # ---- temporal: the current fact must be returned, not the superseded one ----
 ("q51","temporal","ember","learning rate",["e04"],"current fact is written in Chinese; only the superseded item is in English"),
 ("q52","temporal","ember","蒸馏温度现在是多少",["e02"],"e03 superseded"),
 ("q53","temporal","ember","回放缓冲区容量",["e06"],"current item says 'replay buffer'; superseded e07 uses the query's wording"),
 ("q54","temporal","ember","Ember submission deadline",["e19"],"e20 superseded, near-identical"),
 ("q55","temporal","tern","Tern 蒸馏温度",["t02"],"t03 superseded"),
 ("q56","temporal","tidepool","minimum supported Rust version",["p03"],"p04 superseded, near-identical"),
 ("q57","temporal","lanternbot","Lanternbot 部署在哪台机器",["l04"],"l05 superseded"),
 ("q58","temporal","ledger","储蓄目标",["k04"],"k05 superseded (English)"),
 ("q59","temporal","homemove","搬家日期",["h02"],"h03 superseded, near-identical"),
 ("q60","temporal","tidepool","专注时间是几点",["g09"],"target is global; g10 superseded, near-identical"),
]

CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
LATIN_RE = re.compile(r"[A-Za-z]")


def detect_lang(body):
    """Mechanical language label: no CJK -> en; CJK and no ASCII letters -> zh; both -> mixed."""
    has_cjk = bool(CJK_RE.search(body))
    has_lat = bool(LATIN_RE.search(body))
    if has_cjk and has_lat:
        return "mixed"
    return "zh" if has_cjk else "en"


def scope_domain(scope):
    if scope == "global":
        return None
    kind, name = scope.split(":", 1)
    return name if kind == "domain" else PROJECT_DOMAIN[name]


def build_corpus():
    corpus = []
    for scope, rows in ITEMS.items():
        dom = scope_domain(scope)
        for (iid, k, date, body, opts) in rows:
            kind = KIND[k]
            sens = opts.get("sens", "restricted" if dom in RESTRICTED_DOMAINS else "normal")
            sup = opts.get("sup")
            valid = not (sup or opts.get("retracted"))
            corpus.append({
                "id": iid, "scope": scope, "sensitivity": sens, "kind": kind,
                "lang": detect_lang(body), "body": body, "created_at": date,
                "valid": valid, "superseded_by": sup,
                "trust": opts.get("trust", DEFAULT_TRUST[kind]),
            })
    return corpus


def build_queries():
    out = []
    for (qid, cat, proj, text, rel, note) in QUERIES:
        out.append({
            "id": qid, "text": text, "issued_from": "project:" + proj,
            "allowed_scopes": ["project:" + proj, "domain:" + PROJECT_DOMAIN[proj], "global"],
            "relevant": rel, "category": cat, "note": note,
        })
    return out


def validate(corpus, queries):
    by_id = {}
    for it in corpus:
        assert it["id"] not in by_id, "duplicate id " + it["id"]
        by_id[it["id"]] = it
    for it in corpus:
        sup = it["superseded_by"]
        if sup:
            assert sup in by_id, (it["id"], sup)
            assert by_id[sup]["valid"], "successor must be valid: " + sup
            assert by_id[sup]["scope"] == it["scope"], "successor in other scope: " + it["id"]
            assert by_id[sup]["created_at"] > it["created_at"], "successor must be newer: " + it["id"]
            assert not it["valid"]
        assert 0.0 <= it["trust"] <= 1.0
    cats = {}
    for q in queries:
        cats[q["category"]] = cats.get(q["category"], 0) + 1
        assert q["relevant"], q["id"]
        for r in q["relevant"]:
            assert r in by_id, (q["id"], r)
            assert by_id[r]["valid"], "relevant item must be current: %s %s" % (q["id"], r)
            assert by_id[r]["scope"] in q["allowed_scopes"], "relevant item out of scope: %s %s" % (q["id"], r)
    return cats


def main():
    corpus = build_corpus()
    queries = build_queries()
    cats = validate(corpus, queries)
    for name, obj in (("corpus.json", corpus), ("queries.json", queries)):
        path = os.path.join(HERE, name)
        data = json.dumps(obj, ensure_ascii=False, indent=1) + "\n"
        with open(path, "w", encoding="utf-8") as f:
            f.write(data)
        print("%s  %d records  sha256=%s" % (name, len(obj), hashlib.sha256(data.encode("utf-8")).hexdigest()))
    langs, scopes = {}, {}
    for it in corpus:
        langs[it["lang"]] = langs.get(it["lang"], 0) + 1
        scopes[it["scope"]] = scopes.get(it["scope"], 0) + 1
    print("lang:", langs)
    print("scope:", scopes)
    print("invalid:", sum(1 for it in corpus if not it["valid"]),
          "superseded:", sum(1 for it in corpus if it["superseded_by"]),
          "restricted:", sum(1 for it in corpus if it["sensitivity"] == "restricted"))
    print("query categories:", cats)


if __name__ == "__main__":
    main()
