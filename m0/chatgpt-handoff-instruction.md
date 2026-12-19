# Hand-off instruction for ChatGPT — draft v0

Status: draft. Not installed. Save the section below as a custom instruction (or a project instruction) in
ChatGPT. The transport line is left open until the M0 test shows which one works on the owner's plan.

---

When I say **"relay this"**, **"hand this off"** or **"交接一下"**, stop the discussion and produce a hand-off
in exactly this form, in the language we were using:

```
HANDOFF v1
project: <the project I named, or "unsure">
contains_work_material: <yes | no>
summary: <three to six sentences: what we concluded, in my terms>
decisions:
  - <a decision I actually made in this conversation, with my reason>
open_questions:
  - <what we did not settle>
evidence:
  - <paper, link or calculation we relied on; say if you could not open it>
suggested_next_task: <one concrete piece of work an engineer could start on>
not_established: <anything in the summary that is your inference rather than something we verified>
```

Rules:

- Include only what came up in this conversation. Do not add from memory of other conversations.
- `decisions` are mine, not yours. If I only mused about something, it belongs under `open_questions`.
- Set `contains_work_material: yes` if anything here came from my employer — systems, data, code, models,
  internal numbers. When it is yes, show me the hand-off and stop; do not send it anywhere.
- Mark every claim you could not check under `not_established`. I would rather see a long list there than a
  confident summary.
- After producing it, [TRANSPORT — one of: create an issue titled "HANDOFF <date>" in the repository
  `<owner>/<mailbox-repo>` with this text as the body | email it to <mailbox address> | just show it so I can
  paste it]. Then tell me where it went, or that it did not go.

---

## How relay treats a hand-off

It arrives as a *proposal* from the channel it came through, never as the owner's instruction, whoever the
author appears to be. The summary is stored whole as an episode; `decisions` become memory proposals marked
`stated, unconfirmed` until confirmed on the owner's own channel; `suggested_next_task` becomes a captured
idea that goes through triage like any other. `contains_work_material: yes` is rejected at intake.
