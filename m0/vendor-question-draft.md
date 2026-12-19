# Draft: question to Anthropic about unattended personal use

Status: **draft only — not sent.** It would go out in the owner's name, so he sends it or tells me to.
Contact route: the "questions about permitted authentication methods" link on the Claude Code legal page
(per `research/notes/01` §2.4). Fill in the bracketed parts.

---

Subject: Is a personal scheduler driving Claude Code on my own plan within ordinary individual use?

Hello,

I am an individual subscriber on the [Ultra] plan and would like to confirm that a setup I am planning is
within the plan's terms before I rely on it.

**What I plan to do**

- I am the only user. All work is on my own personal projects (research code, side projects, writing).
- A small script on my own machine keeps a list of my tasks. When there is capacity, it starts the official,
  unmodified Claude Code client — headless (`claude -p`) or a cloud session — on one task at a time, signed in
  with my own plan login, and records the result.
- Some tasks originate from ideas I dictate to another assistant product on my phone, which passes my words
  to my script as text. That assistant never receives model output from Claude and never has my Claude
  credentials; it only files the task.
- The script enforces limits I set: one session at a time, a cap on sessions per day, and a ceiling well
  below my weekly limit so that my own interactive use is never affected. Usage credits are turned off.
- I do not share the account, resell access, proxy requests for anyone else, or use any third-party client
  with my plan credentials.

**My questions**

1. Is this within "ordinary, individual usage" of Claude Code on a personal plan?
2. Does it matter that a task's text was first dictated to a different vendor's assistant, given that only my
   own script and the official client ever talk to Claude?
3. Is there a level of unattended use (sessions per day or share of the weekly limit) above which you would
   prefer I use API billing or the plan's monthly API credits instead?
4. For scripted headless runs on the plan login, is `claude setup-token` the intended authentication method?

If any part of this is not permitted I will change it; I would rather ask than assume.

Thank you,
[name]
[account email]
