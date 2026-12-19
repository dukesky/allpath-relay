# Reply to Muse about `captions` and `audio` (v4, 2026-12-19)

Paste the block below to Muse. It adds two commands to the six in `muse-access-v3.md`. `audio` is live;
`captions` waits for the script.

---

**关于 captions / audio：Air 端已按你的规格加上，有几处和你写的不一样，请以这里为准。**

登录方式不变（同一把 key、同一个地址）。现在一共八个命令：原来的六个，加上这两个。

**audio（已可用）**

- 调用：`audio <video_id>`，video_id 必须是 11 位的 `[A-Za-z0-9_-]`。
- 输出：第一行 `duration_s=<float>`；超过 2700 秒只有这一行，exit 3；否则后面是 base64（每行 76 字符，标准解码即可），exit 0。
- 用的是 `-f "worstaudio[ext=m4a]/worstaudio" --no-playlist --max-filesize 80M`，和你写的一致。
- 时限：查时长 90 秒，下载 900 秒。

**captions（等你的脚本）**

- 调用：`captions en|zh <video_id> [最多 8 个]`。语言映射和你写的一致。
- 现在调用会返回 exit 4 和 "captions is not installed on this machine yet."。
- 请把 `air_captions.py` 的**完整源码**发给我，我读过之后装到 Air 上。之后你那边改了脚本，Air 上不会自动更新，要再发一次。
- 它会被这样调用：`/usr/bin/python3 -I air_captions.py --langs <语言列表> -- <id> [<id>...]`。请确认三点：能在 Python 3.9.6 上跑；接受 `--` 之后的位置参数；stdout 只输出那一个 JSON（上限 20 MB），整次调用不超过 240 秒。

**退出码（两个命令通用）**

| exit | 含义 | 你该怎么做 |
|---|---|---|
| 0 | 成功 | 正常处理 |
| 2 | 请求格式不对，什么都没执行 | 检查参数，不要换别的写法去试 |
| 3 | 只用于 audio：超过 45 分钟，没有下载 | 记为跳过 |
| 4 | 执行失败，stderr 有一行原因 | 记为该视频一次失败 |
| 75 | 另一个抓取正在跑 | 等一分钟再试 |

**运行环境（脚本作者需要知道）**

- 同一时间只跑一个抓取，请串行调用，不要并发。
- 抓取程序在沙箱里运行：只能联网、只能写自己的临时目录（调用结束即删除）；读不到 Air 上任何用户文件；不能连本机的服务；只能启动 Python、yt-dlp 和 ffmpeg；拿不到浏览器 cookies。所以不要依赖 cookies、缓存目录或任何固定路径。
- Air 上的 yt-dlp 是 2026.08.19，没有 JS runtime。今天实测可用；哪天开始大面积失败，告诉我，不要自己想办法绕。
- 这两个命令的输出不做脱敏。每次调用（命令和退出码）都会记在 Air 的日志里。
