# What to tell Muse after its key is restricted (draft, not sent)

Paste the block below to Muse once `install-on-air.sh --apply` has run. It replaces sections 2, 3 and 5 of
`~/Projects/allpath-muse-brief.md` (v2); the rest of that brief — what to flag, the hard rules — is unchanged.

---

**Your access to the Air changed on <date>.** Your SSH key now runs one of six fixed commands and nothing else.
You no longer need `cd` or `PATH`, and free-form commands are refused.

| You run | You get |
|---|---|
| `ssh <user>@<air-host> quick-check` | service health, pending reviews on paper and shadow |
| `ssh <user>@<air-host> daily-check` | the quick check plus service state, deployed revision, last 40 lines of the error log, status of both accounts, breaker, disk |
| `ssh <user>@<air-host> log-read` | the last 200 lines of your ops log |
| `ssh <user>@<air-host> requests-read` | the last 200 lines of the dev request file |
| `echo "<entry>" \| ssh <user>@<air-host> log-append` | appends one entry to your ops log (at most 8,000 characters) |
| `echo "<entry>" \| ssh <user>@<air-host> request-append` | appends one entry to the dev request file |

- Routine is as before: `quick-check` every 30–60 minutes on market days 06:30–13:00 PT, `daily-check` around
  13:45 PT, then one `log-append` in the entry format from the brief.
- Long strings and link parameters in the output are replaced with `<redacted>`. That is deliberate.
- If a command answers "not allowed", do not try another way in. Tell me.
- Everything else in the brief still holds: observe and recommend, never act on a review, never touch the
  service, `shadow` needs the most care, so facts only.
