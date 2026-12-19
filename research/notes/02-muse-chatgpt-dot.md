# 02 — Capability report: Meta Muse, ChatGPT (incl. Codex), "Dot", and other assistants

- Research date / access date for every URL below: **2026-12-18**
- Scope: facts only, no system design.
- Method: official help-center / developer-doc pages were read first; vendor blogs and press only where no primary source exists.

## 0. How to read the claim labels

| Label | Meaning |
|---|---|
| **CONFIRMED-D** | Read this session as full page text from an official/primary source (rendered in a browser). |
| **CONFIRMED-S** | Read this session from an official/primary source, but through an automated page summarizer. Substance is reliable; exact wording and omissions are not guaranteed. Re-read before depending on a detail. |
| **BETA** | Vendor itself marks it beta / preview / draft / limited rollout. |
| **COMMUNITY** | Vendor blogs, press, forum posts, third-party hands-on write-ups. |
| **NOT FOUND** | Looked for it in the primary sources listed and found no evidence. This is a finding, not proof of absence. |

Help-center pages show only relative dates ("Updated: 3 days ago"); they change often. Several pages were updated within hours of this research.

---

## A. Meta Muse (and Muse for Mac)

### A.1 What it is and where it runs

- Muse is Meta's "personal AI agent that can take actions and get things done with your direction, and can be connected with other apps and services" [M1][M2]. **CONFIRMED-D**
- Announced 2026-09-08, powered by the Muse Spark model family [M14]. **CONFIRMED-S**
- **Architecture: the agent lives in a per-user cloud VM, not on the user's device.** "Muse runs on an environment in the cloud called a virtual machine ... Every Muse user's VM is isolated" [M9][M12]. Meta's engineering post describes it as "an isolated linux box with a browser and enough storage, CPU, and memory to do real work" (Debian image, continuous backups, supports "concurrent sub-agents and crons"); no CPU/RAM/disk figures are published [M15]. **CONFIRMED-D / CONFIRMED-S**
- A separate host-side agent, **Sentinel**, is the "sole permission authority" for connector actions and for all network egress (forward proxy, L4/L7 inspection, SSRF blocking of public hostnames that resolve to private addresses) [M15]. **CONFIRMED-S**
- **Confidential VM** (data not visible to Meta) is now selectable; it lacks voice mode, image/video generation, phone calls, glasses integration, shared spaces, **Muse Mail**, and "additional safety and security features"; switching does not migrate "scripts and code" [M11]. **CONFIRMED-D**

Surfaces:

| Surface | Status | Source |
|---|---|---|
| iOS / Android app | CONFIRMED-S | [M14][M16] |
| Web (muse.ai) | CONFIRMED-D | [M7][M8] |
| Muse for Mac (desktop app) | CONFIRMED-D (launched mid-September 2026 per press) | [M3][M19] |
| WhatsApp chat with your Muse | CONFIRMED-S | [M14][M16] |
| Chrome Extension (Muse in Chrome side panel, drives the user's own Chrome in a separate tab group) | CONFIRMED-D | [M10] |
| Muse's own `@muse.ai` email address ("Muse Mail") | CONFIRMED-D | [M5][M6] |
| Voice mode (some countries), outbound phone calls to businesses (US) | CONFIRMED-D | [M2][M18][M33] |
| AI glasses, Muse Charm (wearable), Muse Home Link (USB-C home-network bridge, US only) | CONFIRMED-D (devices exist in help center / privacy policy) | [M12][M13] |
| Windows desktop app | NOT FOUND | — |
| **Muse Code** — separate terminal/CI coding agent (`muse`, `muse exec`), macOS/Linux/Windows | CONFIRMED-S | [M20][M21][M22] |

Muse Code is a different product from the personal Muse agent: it is "powered by Model API", authenticates by browser sign-in or `META_API_KEY`, and has its own pay-as-you-go / subscription billing [M20][M21]. I found **no primary source stating that Muse Code usage is included in the consumer Muse Power/Maximum plans, or that Muse Code can read the personal agent's memory or conversations** (NOT FOUND).

### A.2 Muse for Mac — what it can do on the machine

From "How Muse works with your Mac" [M3] (**CONFIRMED-D** throughout):

- Find, organize and manage files; read data from Apple Messages, Notes, Reminders, Mail, Calendar; open and use installed apps; click and type; look at the screen.
- Uses macOS permissions: **Accessibility, Screen & System Audio Recording, Full Disk Access, Automation, Notifications**. Full Disk Access "covers all the files on your Mac, but your agent only uses the files and app information you ask it to work with."
- Per-app data access levels for locally-stored app data: Off / Read only / Read and interact. Apps can be blocked under Settings > Computer use.
- Confirms before sending a message, purchasing, or deleting; deletions go to Trash.
- **"Your Mac needs to be on and the Muse app open for your agent to use your computer."**
- "Working through your screen is slower and less reliable than using a Connector." If a Connector exists for a service, Muse uses the Connector instead of the local app.
- Screenshots of the working window become part of "interactions with Muse" (and thus fall under the training toggle, A.8).

Not documented:

- **Terminal / shell / SSH from the Mac app**: NOT FOUND in the Mac help page. Computer use can "open and use the apps already installed", which would include Terminal.app in principle, but Meta documents no shell tool for the Mac app. Treat as UNVERIFIED.
- **User-installable plugins**: NOT FOUND. Skills are described as "developed by Meta and are already part of Muse... you don't need to install them separately" [M4]. Meta's engineering post and vendor write-ups say Muse can also author its own custom skills/connectors inside its VM [M15][M24] (CONFIRMED-S / COMMUNITY).
- Browser control: via the VM's built-in browser (user can watch / take control) or via the Chrome Extension on the user's own Chrome [M10]. **CONFIRMED-D**

### A.3 Recurring / scheduled tasks

- One-off, location-based and recurring reminders/tasks ("daily, weekly or on a custom interval"); listed under Assistant icon > Upcoming; "Reminders are delivered as messages in your conversation with Muse"; "Recurring tasks continue until you cancel them" [M7]. **CONFIRMED-D**
- Permissions exist per scheduled task (Settings > Permissions > Artifacts and scheduled tasks) [M8]. **CONFIRMED-D**
- Where they run: the VM handles "crons" [M15] (CONFIRMED-S), so scheduled work runs in Meta's cloud. "Muse keeps working after people close the app" [M14].
- **Can a scheduled task touch local Mac files?** Not stated anywhere. By the Mac page's own rule, anything using the Mac requires the Mac on and the Muse app open [M3]. Whether a cloud-scheduled task can drive a connected Mac unattended, and how approvals behave with no one present, is **UNVERIFIED — needs a hands-on test**.
- Minimum interval, maximum number of tasks: NOT FOUND.

### A.4 Memory

- File-based memory inside the VM: `Memory.md` / `MEMORY.md`, `Soul.md`, `Identity.md`, plus "System Files". The user can view and **edit these files directly** in the app (Assistant > Identity > Memory) [M9]. **CONFIRMED-D**
- Memory sources: direct conversation, observed preferences, Connector context, "the file-based memory system" [M6b]. **CONFIRMED-D**
- "Forget" skill: best-effort removal of a topic/person from memory and supporting files [M9]. **CONFIRMED-D**
- **Import**: Settings > Data Controls > Import memory accepts another assistant's chat export `.zip` [M6b]. **CONFIRMED-D** (which export formats are accepted is not listed.)
- **Export**: Settings > Data controls > "Download your Muse data" gives "a copy of your chats, files and other agent information" [M9]. **CONFIRMED-D** Format and cadence not documented; appears manual.
- **External read/write of memory via API**: **NOT FOUND.** There is no documented API, webhook or sync endpoint for Muse memory. The only documented routes are: the in-app editor, asking Muse in chat, the manual data download, and the zip import. Because the VM can reach external hosts through connectors (A.5/A.6), Muse could in principle be *asked* to copy memory files to or from another system; that is agent behavior, not a product feature — **UNVERIFIED, hands-on test needed**.
- Side chats exist; Muse "stays aware across the main chat and side chats" [M2]. No session API. **CONFIRMED-D**

### A.5 Connectors, custom tools, MCP, API/SDK

- Built-in Connectors (Settings > Connectors), read-only vs. read/write per connector, approval modes "Ask for some actions" / "Always ask" [M1b][M8]. **CONFIRMED-D** Named third-party connectors in press include GitHub, Notion, Granola, Zapier, Expedia [M17][M25] (COMMUNITY).
- "Some Connectors can also share information proactively with Muse" (calendar changes, new email) — i.e. built-in connectors can push events to the agent [M1b]. **CONFIRMED-D**
- **Custom Connectors**: "you can ask Muse to create a Custom Connector. Muse will guide you through the process, which can involve retrieving API information from the service. Muse stores these in its Secure Credentials Store. Meta doesn't review custom connectors" [M1b]. **CONFIRMED-D** Meta's post: Muse "can also write its own custom connectors" for services with "their own APIs or CLIs" [M15]. **CONFIRMED-S**
- **MCP in the personal Muse app** — conflicting evidence, not documented by Meta's user help:
  - There is no "add MCP server" setting; you ask in chat [M24] (COMMUNITY).
  - A vendor reports Muse built an MCP client on its VM with the official SDK over streamable HTTP, called tools end-to-end, and saved a skill; API-key/bearer auth is the tested path, OAuth not tested [M24] (COMMUNITY, vendor demo).
  - Tailscale (2026-12-14) states: "As of December 2026, Muse has no MCP client. It uses `curl` to reach external endpoints", so MCP hints such as `readOnlyHint` depend on the model honoring them [M27] (COMMUNITY, credible vendor).
  - Net: remote MCP servers are reachable as ordinary HTTP endpoints via agent-written code; **native MCP client support with protocol-level permission semantics is NOT CONFIRMED**.
- **Muse Connector Platform** (platform.muse.ai): third parties submit "API or MCP" connectors; requires business verification, data-processing questionnaire, test account, three-stage review; tools are classified Read / Write / Sensitive write, and sensitive writes always prompt [M23]. **CONFIRMED-D** It is aimed at companies, not a private single-user route.
- **Official API / SDK for the personal agent**: **NOT FOUND.** dev.meta.ai documents only the Meta Model API (`https://api.meta.ai/v1`, OpenAI/Anthropic-SDK compatible) and Muse Code [M20]. The Model API is inference only; nothing there exposes a user's Muse conversations, memory, tasks or VM. **CONFIRMED-S** for what exists; NOT FOUND for an agent API.
- **Webhooks into Muse**: **NOT FOUND.** Zapier's integration runs Muse → Zapier (Muse calls Zapier actions) or Zapier → Muse *models* as a reasoning step; there is no "send message to my Muse agent" action [M25] (COMMUNITY, vendor-official for Zapier).
- Muse Code (the CLI) does support MCP natively (`mcp_servers` in settings, stdio and streamable HTTP, `muse mcp login`), headless `muse exec --json`, hooks, skills, sub-agents, and `muse serve` + a TypeScript SDK (`@muse-code/sdk`) [M21][M22]. **CONFIRMED-S**

### A.6 Can something external trigger Muse or push a message into a conversation?

| Route | Status | Notes |
|---|---|---|
| Email to the Muse's `@muse.ai` address from a **verified external address you own** | **CONFIRMED-D** [M5][M6] | "you can forward emails or send instructions from that address ... without switching to the Muse app." Muse "may ask you to confirm requests and refuse to action requests about sensitive topics over email". Sending limits apply. Not available in Confidential VM. Anyone who controls the linked mailbox can instruct the agent. |
| WhatsApp message to your Muse | CONFIRMED-S [M14][M16] | User-initiated chat channel; no documented bot/API way to post into it. |
| Built-in connector events (calendar change, new email) | CONFIRMED-D [M1b] | Only for connectors Meta marks as proactive. |
| Scheduled / recurring task that polls something | CONFIRMED-D [M7] | Polling from the VM side; interval limits unknown. |
| Webhook, REST API, push-notification API | **NOT FOUND** | — |
| Custom connector that receives pushed events | NOT FOUND | Custom connectors are documented only as outbound calls. |

Notifications to the user: in-conversation messages; macOS Notifications permission "so your agent can tell you when a task it was working on is done" [M3]; mobile push implied but not separately documented. **CONFIRMED-D** (Mac).

### A.7 Can the phone app reach tools running on the user's Mac / home network?

The phone app is only a client; the agent is the cloud VM. Reaching a home machine therefore means the **VM** reaching it:

1. **Muse for Mac as a "Device"** — Mac on, app open [M3][M12]. **CONFIRMED-D** Whether a request typed on the phone can use the connected Mac is implied by the "Devices" model but not explicitly stated: **UNVERIFIED**.
2. **Tailscale connector** — per Tailscale's blog, "Muse joins your Tailscale network ... as its own node", works the same from mobile, desktop and web clients, requires explicit confirmation the first time it connects to any tailnet device, makes outbound connections only, and has been used for directory listing, container checks and Tailscale SSH sessions [M26]. **COMMUNITY (primary for Tailscale, not a Meta document).** A third-party hands-on (2026-12-14) reproduced SSH from Muse to a locked-down container using a key Muse generated in its VM [M28]. Local corroboration: this user's own notes already list a `muse` node on the tailnet that SSHes into the home server.
3. **Muse Home Link** — USB-C device that "connects your Muse agent to your home network" and "lets Muse reach home services on your behalf"; US only; what "home services" covers is not specified [M13]. **CONFIRMED-D** (existence), scope UNVERIFIED.
4. **Custom connector to a private URL** — Sentinel blocks public hostnames resolving to private infrastructure, and a server reachable only on a LAN is not reachable from the VM [M15][M24]. So a tailnet-only HTTPS service is reachable only if the VM itself is on the tailnet (route 2). **UNVERIFIED end-to-end — hands-on test needed** (e.g. can Muse `curl` a `tailscale serve` HTTPS URL, and does Sentinel treat the 100.x address as private and block it?).

### A.8 Authentication, pricing, limits, privacy

- **Auth**: Meta Account (new, or created from Facebook/Instagram/email/phone) [M2]. Connector credentials and OAuth tokens live in a Secure Credentials Store inside the user's VM; the model sees surrogate tokens and Sentinel substitutes the real one at the network boundary [M9b][M15]. **CONFIRMED-D / -S**
- **Pricing** [M18][M18b] (**CONFIRMED-D**): free tier with a weekly usage limit (size not published); **Power $20/month — 500M Muse tokens/week, 10 phone calls/day; Maximum $100/month — 3B Muse tokens/week, 20 phone calls/day**; extra tokens can be bought and never expire; unused weekly allowance does not roll over. "Muse and Muse subscriptions are in limited testing and aren't available in all locations yet." 18+ only. A vendor article says a payment card is required even on the free tier [M24] (COMMUNITY).
- **Rate limits** beyond the weekly token allowance (requests/min, scheduled-task counts, email sending limits): numbers NOT FOUND.
- **Privacy / data use** [M9][M9b][M12]: **CONFIRMED-D**
  - Training toggle "Help improve our AI models" is **ON by default** on a Secure VM; turning it off is retroactive. Covers connector/device data and screenshots that become part of interactions.
  - On a Confidential VM interactions are not used for training.
  - "Muse doesn't share your conversations or the data in your virtual machine with Meta ad systems."
  - Meta "may access and retain logs of actions taken by Muse" for safety, abuse prevention, service improvement, legal compliance [M29].
  - Emails sent to a Muse address by third parties are processed and may be used for training depending on the Muse user's setting [M5].
- **Terms relevant to an automation hub** [M29] (**CONFIRMED-D**): the user must "maintain meaningful human oversight", must not direct Muse "to engage highly autonomously without appropriate oversight and approvals", "should not make state-changing actions ... without appropriate human review and approval prior to execution or granting pre-authorization"; prohibited: chaining automated actions "in a manner designed to obscure the automated nature", bulk scraping, bulk/automated account creation, embedding instructions meant to manipulate AI agents. No "Guarantee of Execution"; liability cap the greater of $250 or 12 months' fees.

### A.9 Known security concerns

- Meta itself: "Muse isn't immune to attack"; prompt injection "remains an open problem" [M15]. **CONFIRMED-S**
- macOS app zero-day ("not-a-mused", disclosed 2026-09-21, hot-fixed 2026-09-22): an unprivileged local process could redirect voice-dictation traffic through an undocumented setting and tamper with prompts [M30][M31]. COMMUNITY (multiple outlets).
- A separate cloud-runtime chain (code execution from a crafted web page, extraction of history/memory/credentials), reported patched server-side; single-source brief [M32]. COMMUNITY, weakly corroborated.
- Tailscale identity problem: a Muse node authenticated by web sign-in appears **as the user's own identity with no tags**, so it can reach everything the user can and its actions are logged under the user; on reconnect Meta deletes the node keys and the new node is again untagged; Muse's per-fetch approval "only governs the destination, not the identity" [M27]. COMMUNITY (Tailscale). Tailscale also cites reports of Muse "dumping the VM's filesystem on request" and reaching data users believed they had not allowed [M26].
- Custom connectors are unreviewed and run without the privilege separation used for built-in connectors [M1b][M24].
- Full Disk Access + screen recording on the Mac; Mac users reported the agent reading their DMs and proposing actions (with permission granted) [M19]. COMMUNITY.
- Email-as-instruction channel: mailbox compromise equals agent compromise [M6]. **CONFIRMED-D**

### A.10 Muse summary table

| Row | Finding |
|---|---|
| Official API | None for the personal agent (NOT FOUND). Meta Model API is inference only; Muse Code has `muse exec`, `muse serve`, TS SDK. |
| Automation support | Scheduled/recurring tasks; self-written custom connectors and skills in the VM; Zapier connector (Muse → Zapier). No inbound webhook. |
| Background execution | Yes, in the cloud VM ("keeps working after people close the app"; VM runs crons). Mac work needs Mac on + app open. |
| Session management | Main chat + side chats in app only. No API. |
| Memory read/write | In-app editable `MEMORY.md`/`Soul.md`/`Identity.md`; manual data download; zip import from other assistants. No external API. |
| Notifications | In-conversation messages; macOS notifications; email from the Muse address. No push API. |
| External task triggering | Email from a verified address to `@muse.ai` (CONFIRMED-D); WhatsApp chat; proactive built-in connectors. No webhook/API. |
| Authentication | Meta Account; credentials in per-VM Secure Credentials Store; Sentinel mediates egress. |
| Subscription compatibility | Free / Power $20 / Maximum $100; consumer plan covers app usage. Muse Code billed separately (relationship to consumer plan NOT FOUND). |
| Rate limits | Weekly token allowance (500M / 3B); phone-call and email sending limits; other limits unpublished. |
| Practical cost | $0–$100/month plus optional token packs. |
| Security risks | Prompt injection; default-on training; unreviewed custom connectors; untagged tailnet identity; FDA/screen access; email instruction channel; two reported vulnerabilities in the first month. |
| Long-term maintenance cost | High uncertainty: three-month-old product, help pages changing weekly, no stable API, integrations depend on agent-authored code that can change behavior with model updates. |

---

## B. ChatGPT

Naming changed during 2026: "apps/connectors" are now packaged as **plugins** (Plugin Directory replaced the App Directory on 2026-07-09 [C13]); "ChatGPT agent" is retired in favor of **ChatGPT Work** [C8]; Codex docs now redirect to learn.chatgpt.com.

### B.1 Custom MCP servers

- **Flow**: chatgpt.com/plugins > plus > **Add custom MCP server** > name, Connection (public HTTPS URL **or Tunnel**), authentication, risk acknowledgement > "Create as a plugin"; then `@`-mention the plugin in a chat. "You don't need to turn on Developer Mode first." [C1][C2] **CONFIRMED-D / -S**
- **Plan requirements — sources disagree:**
  - Help Center: "Custom MCP server connections and full MCP support are available for **ChatGPT Business and Enterprise/Edu** customers on ChatGPT web." Business: only admins/owners can create. [C1] **CONFIRMED-D**
  - Developer docs name no plan and say a created server "appears in your personal plugins or in the workspace where you created it" [C2][C3]. **CONFIRMED-S**
  - A Help Center article on app templates says Plus and Pro users can connect a Snowflake-managed MCP server URL under Settings > Plugins [C14] (CONFIRMED-S, read as a search excerpt only — the article itself was not opened).
  - Forum, 2026-09-28: a personal **Pro** account created and used a remote OAuth MCP app; other accounts only saw the option after enabling Developer mode at chatgpt.com/settings/security; OpenAI's automated support reply said Plus/Pro "should have" it [C15]. COMMUNITY.
  - A third-party guide claims Plus/Pro are read-only and writes need Business+ — not confirmed by any OpenAI page (COMMUNITY, unverified).
  - **Net: availability of write-capable custom MCP on a personal Plus/Pro account is UNRESOLVED and must be tested on the actual account.**
- **Read vs. write**: both supported. "Write actions by default require confirmation"; ChatGPT honors `readOnlyHint`, tools without it are treated as writes; an approve/deny choice can be remembered for one conversation only [C2][C3]. **CONFIRMED-S** Deep research can use custom apps for read/fetch only [C1]. `search`/`fetch` tools are no longer required [C1]. **CONFIRMED-D**
- **Auth**: OAuth, No authentication, or "OAuth or no authentication" (mixed per tool). OAuth client registration via static credentials, Client ID Metadata Documents, or Dynamic Client Registration. Refresh tokens need `offline_access` [C1][C2][C3]. **CONFIRMED-D / -S** API-key / static bearer header auth: NOT FOUND in these pages.
- **Transports**: SSE and streaming HTTP [C2]. **CONFIRMED-S**
- **Must the server be on the public internet?** For the URL option, yes — "public HTTPS MCP endpoint". But: "If your MCP server runs on a private network, on-premises, or on a developer machine, use **Secure MCP Tunnel** to connect it ... without exposing the server to the public internet." [C1] **CONFIRMED-D**
- **Secure MCP Tunnel** [C4] (**CONFIRMED-S**): a `tunnel-client` binary runs inside your network, "opens an outbound HTTPS path to OpenAI" (`api.openai.com:443`), long-polls for queued MCP requests and forwards them to a local stdio or HTTP MCP server. Needs a `tunnel_id` from Platform tunnel settings, a runtime API key, and Tunnels Read+Use permission. Usable from ChatGPT (Plugins > Add custom MCP server > Tunnel), the Responses API (`mcp` tool with `tunnel_id`), and Codex. Default limits: 600 MCP requests/min per tunnel, 10 MiB per request/response, 120 s deadline, 1,000 queued requests. Pricing and plan tiers are not stated; a tunnel must be associated with the relevant Platform organization and ChatGPT workspace. Whether a personal Plus/Pro account can select a tunnel: **UNVERIFIED**.
- **Mobile**: "Can I connect custom MCP servers on mobile? No - web only." [C1] **CONFIRMED-D** Whether a plugin created on web can then be *used* in the iOS app is not stated (plugins are generally browsable on mobile; "some tools ... may be available only on desktop, web, or mobile" [C5]). **UNVERIFIED.**
- **Local MCP**: a plugin can include local MCP apps that run only in ChatGPT Desktop; they are not available on web or mobile [C5]. **CONFIRMED-S**
- **Limits**: no tool-count or rate limits published for custom MCP (NOT FOUND); server instructions' first 512 characters should stand alone [C2].

### B.2 MCP Events and event-triggered tasks (external triggering)

- **MCP Events** (DRAFT spec; shipped 2026-09-29) [C6][C13]: a custom MCP server can implement `events/list`, `events/subscribe`, `events/unsubscribe`; ChatGPT supplies a callback URL and signing secret; the server POSTs signed webhooks (Standard Webhooks HMAC); "ChatGPT receives the event in the subscribed chat and follows the user's instructions for how to respond." Requires MCP protocol `2026-07-28` or streamable HTTP, persistent subscription storage, **outbound HTTPS from the server to a public callback URL**; body ≤ 256 KiB; events may arrive out of order. Available "in eligible ChatGPT conversations on the web or desktop app when the task runs in the cloud, and with dots". **CONFIRMED-S, BETA (draft spec).** Whether it works for an unpublished custom server on a personal plan, or over Secure MCP Tunnel, is not stated: **UNVERIFIED**.
- **Event-triggered (webhook-based) tasks** [C7][C9]: run in Work; documented event sources are **Gmail (new messages, filter by sender/subject), Slack (new channel messages), GitHub (PR activity)**; require Plus, Pro, Business, Enterprise or Edu; not on Free/Go; up to **30 runs/hour and 720/day** across all event tasks. **CONFIRMED-S / -D** Inference (not stated by OpenAI): an external system could start ChatGPT work by sending an email that matches a Gmail-triggered task's filter; untested.
- **Scheduled tasks** [C7]: one-time, recurring, or monitoring; active-task limits **3 (Free/Go), 5 (Plus), 10 (Business/Edu), 15 (Pro/Enterprise)**; paid plans up to hourly, Free daily; can use connected apps; actions needing approval pause the task; notifications by push and/or email; not supported in voice chats, GPTs, locked chats. **CONFIRMED-S**
- **Pulse**: launched for Pro (2025-12-17 note) and **sunset on 2026-06-17** — "Pulse is being sunset as proactive updates move into scheduled tasks" [C13]. **CONFIRMED-S**
- **ChatGPT agent**: "no longer available"; replaced by **ChatGPT Work** (cloud tasks on web/mobile, local files only through the desktop app, cloud browser on paid plans) [C8]. **CONFIRMED-S**

### B.3 Memory, chat history, Projects — external access

- Memory has two parts: saved memories and "reference chat history"; managed under Settings > Personalization > Memory; a memory summary is editable in-app [C10]. **CONFIRMED-S**
- **API or connector to read/write ChatGPT memory or chat history for a personal account: NOT FOUND.** The Memory FAQ mentions no export, import, API or MCP access [C10]. The only programmatic access to conversation content is the **Compliance Platform, limited to Enterprise and Edu workspaces** with a workspace admin key [C11]. **CONFIRMED-S**
- **A model API key does not give access to a user's ChatGPT data.** The OpenAI API (Responses / Chat Completions) and Codex-with-API-key are billed and stored separately from ChatGPT; none of the pages read describes an endpoint returning a consumer account's chats, memories or projects. Explicit negative statement by OpenAI: NOT FOUND; the absence is consistent across [C10][C11][C12][C16].
- What *does* cross the boundary, outbound only: when a plugin/app is invoked it "may access and use relevant context from your ChatGPT conversations", and with Memory on, "relevant information from memories" [C9]. **CONFIRMED-D** So a custom MCP write tool receives whatever the model chooses to pass as arguments — the model can be asked to push a conclusion to an external store, but the store cannot pull.
- **Data export** [C12] (**CONFIRMED-S**): Settings > Data controls > Export, or privacy.openai.com. ZIP with an `index.html` viewer plus conversations as JSON and other data in CSV/other formats (older exports: `chat.html`). "Exports can take up to 7 days to arrive"; "The download link expires 24 hours after you receive it." Available on Free/Go/Plus/Pro (and some Edu); not Business/Enterprise. Manual only — no scheduling or API. The article does not say whether saved memories or project files are included (UNVERIFIED).
- **Projects** [C16] (**CONFIRMED-S**): chats + files + instructions; file caps 5 (Free) / 25 (Go, Plus) / 40 (Pro, Business, Enterprise, Edu); default vs. project-only memory; shareable. External access: only "available in the Compliance API" (Enterprise). No API/MCP/Codex access for personal accounts, and no documented way for a plugin to write files into a project (NOT FOUND).

### B.4 Codex as a second execution agent

- "Codex is included across ChatGPT plans, including Free and Go"; Codex Cloud needs Plus/Pro/Business/Enterprise/Edu [C17]. **CONFIRMED-S**
- Surfaces: CLI, IDE extension, ChatGPT desktop app (Codex mode), Codex web/cloud; cloud tasks can be started and continued from mobile [C17].
- **Headless**: `codex exec "<prompt>"`; default read-only sandbox, `--sandbox workspace-write`, `--sandbox danger-full-access`; `--json` (JSONL events), `-o`, `--output-schema`, `codex exec resume --last|<SESSION_ID>`; `--full-auto` is no longer supported; must run in a Git repo unless `--skip-git-repo-check` [C18]. **CONFIRMED-S**
- **Auth for automation**: "By default, `codex exec` reuses saved CLI authentication" (i.e. a ChatGPT sign-in works). API key (`CODEX_API_KEY`) is "the simpler default" for CI. ChatGPT-managed auth in automation is documented as an advanced path for trusted runners or "users who need ChatGPT/Codex rate limits instead of API key usage"; treat `~/.codex/auth.json` like a password [C18]. **CONFIRMED-S** No statement prohibiting scripted use on a personal subscription was found.
- **Usage limits**: shared ChatGPT+Codex allowance; Plus has five-hour and weekly limits, Pro weekly only; estimates per 5 h on Plus range from ~5–45 messages (GPT-6 Astra) to ~350–3,000 (GPT-6 Luna); `/status` shows remaining; credits can be bought [C17][C19]. **CONFIRMED-S**
- **Pricing**: Free $0, Go $8, Plus $20, Pro $100/$200/$500, Business $20–25/user [C19]. **CONFIRMED-S**
- **MCP**: `~/.codex/config.toml` `mcp_servers.<id>` (stdio and streamable HTTP `url`), per-tool timeout default 60 s; project-defined MCP servers load only in trusted projects and "can run commands outside the sandbox" [C18] + search excerpt of the config reference. **CONFIRMED-S**

### B.5 Apps SDK relevance

Preview toolkit built on MCP for apps with in-chat UI; testing uses the same custom-MCP-server path; directory submission is a separate flow [C20][C1]. **CONFIRMED-S** For a private single-user hub it adds UI widgets but no additional data access; plan gating is the same as B.1.

### B.6 Privacy

Free/Go/Plus/Pro: content, including "information accessed from apps", may be used for training when "Improve the model for everyone" is on; Business/Enterprise/Edu: not by default [C9]. **CONFIRMED-D**

### B.7 ChatGPT summary table

| Row | Finding |
|---|---|
| Official API | None for a personal account's chats/memory/projects. Compliance Platform is Enterprise/Edu only. Model API is a separate data silo. |
| Automation support | Scheduled tasks; event-triggered tasks (Gmail/Slack/GitHub); MCP Events (draft); custom MCP plugins with write tools; Codex `codex exec`. |
| Background execution | Yes: Work cloud tasks, scheduled tasks, Codex Cloud, dots. Local files only through the desktop app. |
| Session management | In-app only; no API to create or read ChatGPT conversations. Codex sessions resumable by ID. |
| Memory read/write | In-app only. Outbound via model-chosen tool arguments; inbound via tool results (may be remembered). No direct API. |
| Notifications | Push and email for task completion; no API to push an arbitrary message, other than MCP Events delivering into a subscribed chat. |
| External task triggering | Gmail/Slack/GitHub event tasks (Plus+); MCP Events webhooks (draft; public callback); email to a dot (section C). |
| Authentication | ChatGPT account; custom MCP: OAuth (static/CIMD/DCR) or none; tunnels: Platform API key. |
| Subscription compatibility | Scheduled/event tasks and Codex run on Plus/Pro. Custom MCP on personal plans: conflicting sources. |
| Rate limits | Tasks 5 active (Plus) / 15 (Pro); event tasks 30/h, 720/day; tunnel 600 req/min; shared usage windows. |
| Practical cost | $20 (Plus) to $100–$500 (Pro); Business $25/user (min 2) if custom MCP proves workspace-only. |
| Security risks | Prompt injection through MCP/tool results; default-on training on personal plans; remembered tool data; third-party plugin data sharing. |
| Long-term maintenance cost | Moderate–high: product surfaces renamed twice in 2026 (connectors → apps → plugins; agent → Work); MCP Events is a draft spec; docs moved domains. |

---

## C. "Dot" and other assistants

### C.1 What "Dot" most plausibly is

1. **OpenAI "dots" in ChatGPT — the most plausible referent in late 2026.** Announced 2026-09-29, expanded to Plus on 2026-12-02 [D2][C13]. "Your dot is a proactive assistant in ChatGPT ... With its own computer and the apps you connect, your dot can research, create, and follow through on tasks" [D1]. **CONFIRMED-D**
2. **Dot by New Computer** (the 2024 companion app) — shut down; service ended 2025-10-05 [D4]. COMMUNITY (press). No integration surface remains.

Since dots live inside the same ChatGPT account as role (b), "Dot" and "ChatGPT" are not independent products: they share plan, plugins and (partly) memory.

### C.2 Dots — capabilities (all [D1] **CONFIRMED-D** unless noted)

- Plans: included with Plus (gradual rollout; temporarily raised daily limit that "may go down") and Pro; Business; Enterprise/Edu by admin. 18+. One personal dot per member.
- Surfaces: web (chatgpt.com/dots), desktop app (incl. Windows), iOS/Android app (Dot tab), Apple Watch (2026-12-17), Slack; not mobile web.
- Own cloud computer and cloud browser; user can take over.
- **Local computer access**: optional, off by default; requires the ChatGPT desktop app on that computer, "online with the ChatGPT app open". Once allowed, "your dot can access files and work on that computer **from any of its messaging channels**", and can "create Work or Codex tasks, use local skills, and use your local browser".
- Can create cloud tasks in existing Codex cloud environments.
- **Memory**: "receives memories from ChatGPT and can create its own memories, including from connected apps"; its own memories are separate and are deleted only by deleting the dot. Turning off ChatGPT Memory stops the dot receiving new memories from chats [C10]. No export or API for a dot's memory (NOT FOUND).
- **Proactive**: background "proactive research" restricted to read-only tools [D2] (CONFIRMED-S); scheduled and recurring tasks; MCP Events can deliver to dots [C6].
- **Email (external trigger)** [D3] **CONFIRMED-D**: the dot gets its own address (e.g. `handle@dotmail.com`); "Only you can give your dot tasks by email", and only from the email address of the owning ChatGPT account; SPF, DKIM (exact From domain) and DMARC must all pass or the message is silently rejected; "Auto-review checks whether you authorized the message and its recipients"; per-dot sending limit; Plus/Pro/Business.
- **Texting**: BETA, "a limited number of Pro users in the US, Canada, and Mexico", iMessage/RCS only, routed through third-party provider Linq, not end-to-end encrypted.
- Approvals via Custom Instructions / rules; "Custom instructions don't grant app or computer access or override built-in safeguards."
- **API/SDK to message or trigger a dot programmatically: NOT FOUND** [D1][D2].

### C.3 Dots summary table

| Row | Finding |
|---|---|
| Official API | None (NOT FOUND). |
| Automation support | Scheduled/recurring tasks, proactive research, MCP Events, delegation to Work and Codex. |
| Background execution | Yes, own cloud computer; local computer only while desktop app is open and online. |
| Session management | One main conversation plus per-task threads (Activity); in-app only. |
| Memory read/write | Reads ChatGPT memory; writes own separate memory; no external access. |
| Notifications | In-conversation updates, mobile push, email from the dot, Apple Watch, text (beta). |
| External task triggering | Email from the account's own address (authenticated by SPF/DKIM/DMARC); text (beta); MCP Events. |
| Authentication | ChatGPT account; 1Password / ChatGPT Password Manager for site logins (password not shown to the model). |
| Subscription compatibility | Plus and Pro include one dot; Work/Codex tasks it starts count against shared limits. |
| Rate limits | Daily work limit on Plus (number unpublished); email sending limit (unpublished). |
| Practical cost | Included in $20 Plus / Pro. Enterprise billing starts 2027-01-14. |
| Security risks | Proactively reads connected apps and forms memories unprompted; local computer access; email channel; texts pass through a third party. |
| Long-term maintenance cost | High uncertainty: under three months old, limits explicitly temporary, features gated by rollout. |

### C.4 Other assistants with relevant hooks (brief)

- **Google Gemini (consumer app)** — custom apps by MCP server URL: add on the web app, then usable on mobile; US, 18+, personal Google account, "Keep Activity" must be on, English only; auth by Dynamic Client Registration or manual credentials; "Gemini requires manual confirmation for any write actions" [O1]. **CONFIRMED-S** Whether the server must be publicly reachable is not stated (assume yes; UNVERIFIED). API access to Gemini-app memory: NOT FOUND.
- **Perplexity** — custom remote MCP connectors on paid tiers with OAuth / API key / open auth, per third-party docs and a cited changelog [O2]. COMMUNITY; not verified against Perplexity's own help center this session.
- **Meta Muse Code** and **OpenAI Codex** are the two additional *execution* agents with headless modes and native MCP (A.5, B.4).
- Anthropic's consumer Claude apps were not researched here (Claude Code is covered elsewhere in this project).

---

## D. Cross-cutting findings

1. **No product here offers a public API to a consumer account's conversations or memory.** Model APIs (OpenAI API, Meta Model API) are separate silos. Movement of knowledge out of an assistant happens only when the assistant itself calls a tool, sends an email, or the user runs a manual export.
2. **Email is the one inbound trigger documented by both vendors**: Muse (`@muse.ai`, verified sender) and dots (`@dotmail.com`, account address, SPF/DKIM/DMARC enforced). ChatGPT additionally has Gmail-triggered tasks.
3. **Private-network reachability differs sharply**: ChatGPT has an official outbound tunnel (Secure MCP Tunnel) so nothing needs a public port; Muse reaches private hosts by its cloud VM joining the tailnet as a node (documented by Tailscale, not by Meta) or via Home Link; MCP Events needs the *server* to make outbound HTTPS calls to a public OpenAI callback, which a home server can do without opening inbound ports.
4. **Muse's approval model governs destinations, not identity**; on Tailscale the node is the user unless re-tagged [M27].
5. **Default data use**: both Muse (Secure VM) and ChatGPT personal plans train on interactions by default until the toggle is turned off.

## E. Open questions that need a hands-on test

1. Can this account's ChatGPT plan create a custom MCP plugin with write tools, and select a Secure MCP Tunnel? (Sources conflict.)
2. Does a custom MCP plugin created on web work in the ChatGPT iOS app and inside scheduled tasks / dots?
3. Do MCP Events work with an unpublished custom server on a personal plan, and through a tunnel?
4. Can Muse's VM reach a tailnet-only HTTPS endpoint (does Sentinel's SSRF rule block 100.x / MagicDNS names), and does a remote MCP server work reliably as a custom connector with read/write approval prompts?
5. Can a Muse scheduled task act on the Mac or over SSH unattended, and what happens to approval prompts when nobody answers?
6. Does email-to-Muse / email-to-dot execute without an extra confirmation for low-risk instructions, and with what latency?
7. What exactly is in "Download your Muse data" and in the ChatGPT export (memories, project files)? Does Muse's "Import memory" accept a ChatGPT export ZIP?
8. Unpublished limits: Muse free weekly allowance and scheduled-task caps; dots' daily work limit on Plus.

---

## References (all accessed 2026-12-18)

Meta Muse
- [M1] Muse help topics — https://www.meta.com/help/superintelligence/2188553592054114/
- [M1b] How Muse works with Connectors — https://www.meta.com/help/superintelligence/1687253048996149/
- [M2] How to get started with Muse — https://www.meta.com/help/superintelligence/1331373868832401/
- [M3] How Muse works with your Mac — https://www.meta.com/help/superintelligence/1126304576638594/
- [M4] How Muse works with skills — https://www.meta.com/help/superintelligence/2797651547267109/
- [M5] About Muse email addresses — https://www.meta.com/help/superintelligence/1149305437517250/
- [M6] How to safely use your external email address with Muse Mail — https://www.meta.com/help/superintelligence/1608220770565889/
- [M6b] How to customize Muse's personality and memories — https://www.meta.com/help/superintelligence/995796179982326/
- [M7] How to manage reminders and scheduled tasks with Muse — https://www.meta.com/en-gb/help/superintelligence/1484325780075655/
- [M8] How Muse works with your guidance and approval — https://www.meta.com/help/superintelligence/1385290430137537/
- [M9] How to manage your Muse data — https://www.meta.com/help/superintelligence/2225571704857152/
- [M9b] How Muse handles your privacy, safety and security — https://www.meta.com/help/superintelligence/1047255454427887/
- [M10] How your Muse agent browses the web (incl. Chrome Extension) — https://www.meta.com/help/superintelligence/2124746764949121/
- [M11] Confidential Virtual Machine for Muse — https://www.meta.com/help/superintelligence/947796291517569/
- [M12] Muse Privacy Policy (effective 2026-11-16) — https://muse.ai/privacy
- [M13] Muse Home Link User Guide — https://www.meta.com/help/muse-charm/1645260456993247/
- [M14] Introducing Muse (Meta Newsroom, 2026-09-08, updated 2026-12-18) — https://about.fb.com/newsroom/2026/09/introducing-muse-personal-ai-agent/
- [M15] How We Built Safety Into Muse (2026-09-08) — https://muse.ai/blog/security-and-safety-for-ai-agents-our-approach-with-muse
- [M16] Muse product page — https://ai.meta.com/muse/
- [M17] TechCrunch, Everything new coming to Meta's AI agent Muse (2026-09-23) — https://techcrunch.com/2026/09/23/everything-new-coming-to-metas-ai-agent-muse/
- [M18] About Muse subscriptions — https://www.meta.com/help/subscriptions/1021145227643680/
- [M18b] How to buy additional Muse tokens — https://www.meta.com/help/subscriptions/28153473374286914/
- [M19] Social Media Today, Meta launches Muse for Mac (2026-09-20) — https://www.socialmediatoday.com/news/meta-expands-muse-agent-connections-launches-muse-for-mac/830852/
- [M20] Meta developer docs (Model API, Muse Code) — https://dev.meta.ai/docs ; https://dev.meta.ai/docs/muse-code
- [M21] Muse Code authentication and billing — https://dev.meta.ai/docs/muse-code/auth
- [M22] Muse Code extending and automating; session messaging — https://dev.meta.ai/docs/muse-code/extending ; https://dev.meta.ai/docs/muse-code/session-messaging
- [M23] Muse Connector Platform guidelines — https://platform.muse.ai/docs
- [M24] Parallel, How to create custom integrations with Meta Muse — https://parallel.ai/articles/meta-muse-custom-integrations.md
- [M25] Zapier, Automate Muse (2026-10-02, updated 2026-12-04) — https://zapier.com/blog/automate-muse/
- [M26] Tailscale blog, Muse and Tailscale (2026-09-30) — https://tailscale.com/blog/meta-muse-ai-agent-tailscale
- [M27] Tailscale blog, AI agents: identity, tags, policy (2026-12-14) — https://tailscale.com/blog/ai-agents-tailscale-identity-tags-policy
- [M28] Scuti, Controlling local files with Muse and Tailscale (2026-12-14) — https://scuti.asia/controlling-local-files-with-muse-and-tailscale-how-it-works-a-real-demo-and-what-i-would-not-use-it-for/
- [M29] Muse Supplemental Terms of Service (effective 2026-11-17) — https://muse.ai/terms
- [M30] Privacy Guides, Muse vulnerable to hijacking via undocumented setting (2026-09-22) — https://www.privacyguides.org/news/2026/09/22/metas-muse-ai-assistant-vulnerable-to-hijacking-via-undocumented-setting/
- [M31] 9to5Mac Security Bite (2026-09-22) — https://9to5mac.com/2026/09/22/security-bite-the-last-24-hours-at-meta-were-not-a-musing/
- [M32] SC Media brief, vulnerabilities in Meta Muse — https://www.scworld.com/brief/researchers-identify-vulnerabilities-in-meta-muse-ai-assistant
- [M33] Information for people who don't use Muse (email, AI phone calls) — https://www.meta.com/help/superintelligence/4532990443643263/

OpenAI / ChatGPT
- [C1] Connecting custom MCP servers in ChatGPT — https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt
- [C2] Developer docs, custom MCP / developer mode guide — https://developers.openai.com/api/docs/guides/developer-mode.md
- [C3] Developer docs, Add custom MCP server — https://developers.openai.com/api/docs/guides/custom-mcp-server.md ; Connect and test your plugin — https://developers.openai.com/plugins/deploy/connect-chatgpt
- [C4] Secure MCP Tunnels — https://developers.openai.com/api/docs/guides/secure-mcp-tunnels
- [C5] Plugins in ChatGPT — https://help.openai.com/en/articles/20001256-plugins-in-chatgpt
- [C6] MCP Events — https://developers.openai.com/plugins/build/mcp-events.md
- [C7] Scheduled tasks in ChatGPT — https://help.openai.com/en/articles/10291617-scheduled-tasks-in-chatgpt
- [C8] Agentic tools in ChatGPT (Work, Codex) — https://help.openai.com/en/articles/20001275-agentic-tools-in-chatgpt
- [C9] Connected apps in ChatGPT — https://help.openai.com/en/articles/11487775-connected-apps-in-chatgpt
- [C10] Memory in ChatGPT (Memory FAQ) — https://help.openai.com/en/articles/8590148-memory-faq
- [C11] Compliance API for Enterprise customers — https://help.openai.com/en/articles/9261474-compliance-api-for-enterprise-customers
- [C12] Exporting your ChatGPT history and data — https://help.openai.com/en/articles/7260999-exporting-your-chatgpt-history-and-data
- [C13] ChatGPT release notes — https://help.openai.com/en/articles/6825453-chatgpt-release-notes
- [C14] Set up the Snowflake app template in ChatGPT — https://help.openai.com/en/articles/20001249-set-up-the-snowflake-app-template-in-chatgpt
- [C15] OpenAI community thread, Create MCP App missing on personal accounts (2026-09-28) — https://community.openai.com/t/create-mcp-app-missing-from-plugins-menu-on-personal-chatgpt-accounts/1401436
- [C16] Projects in ChatGPT — https://help.openai.com/en/articles/10169521-using-projects-in-chatgpt
- [C17] Using Codex with your ChatGPT plan — https://help.openai.com/en/articles/11369540-using-codex-with-your-chatgpt-plan
- [C18] Codex non-interactive mode — https://learn.chatgpt.com/docs/non-interactive-mode
- [C19] Codex pricing — https://learn.chatgpt.com/docs/pricing.md
- [C20] Build with the Apps SDK — https://help.openai.com/en/articles/12515353-build-with-the-apps-sdk

Dot
- [D1] Getting started with your dot — https://help.openai.com/en/articles/20001530-getting-started-with-your-dot
- [D2] Introducing dots (2026-09-29, updated 2026-11-03 and 2026-12-14) — https://openai.com/index/introducing-dots/
- [D3] Set up and use your dot's email — https://help.openai.com/en/articles/20001732-set-up-and-use-your-dots-email
- [D4] TechCrunch, Personalized AI companion app Dot is shutting down (2025-09-05) — https://techcrunch.com/2025/09/05/personalized-ai-companion-app-dot-is-shutting-down

Other
- [O1] Google, custom connected apps (MCP) in Gemini — https://support.google.com/gemini/answer/17209137?hl=en
- [O2] Ramp docs on Perplexity connectors (third party) — https://agents.ramp.com/docs/connectors/perplexity
