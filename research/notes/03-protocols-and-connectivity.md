# 03 — Protocols and Connectivity for a Single-User, Local-First AI Hub

Research date: 2026-12-18. Scope: facts and options with trade-offs only; this is not a system design.

## How to read this report

Every claim carries one of four labels:

| Label | Meaning |
|---|---|
| **[C] CONFIRMED** | Read in a primary source opened during this session. Reference number given. |
| **[E] EXPERIMENTAL/DRAFT** | Confirmed to exist, but the source itself labels it beta, preview, draft, or research preview. |
| **[R] COMMUNITY-REPORTED** | From third-party articles, forum threads, or a search-engine excerpt of a page that was not opened. Treat as a lead, not a fact. |
| **[U] UNVERIFIED** | From the author's prior knowledge or inference; not checked against a source this session. |

Paragraphs headed "Inference" are the author's reasoning, not sourced facts.
References marked *(excerpt only)* were seen only as search-result excerpts and never support a [C] label.

---

## 1. Model Context Protocol (MCP): current state

### 1.1 Latest revision

- **[C]** The current specification revision is **2026-07-28**; the previous one was 2025-11-25. [1][2]
- **[C]** The maintainers describe it as MCP "transforming from a bidirectional stateful protocol into a request/response stateless protocol." [3]
- **[R]** Next revisions are reported to target a March/September cadence (2027-03-30, 2027-09-28). Not found in the primary pages read. 

### 1.2 What 2026-07-28 changed (all [C] from the official changelog [2] unless noted)

| Area | Change | Consequence for a hub |
|---|---|---|
| Sessions | Protocol-level sessions and the `Mcp-Session-Id` header removed (SEP-2567). Cross-call state uses "explicit, server-minted handles passed as ordinary tool arguments." | A hub server keeps its own state (task IDs, memory keys) in its database; nothing depends on a connection. |
| Handshake | `initialize` / `notifications/initialized` removed. Every request carries protocol version and client capabilities in `_meta`; clients SHOULD send `clientInfo` (SEP-2575). | Any request can hit any instance; a relay or serverless front end becomes simple. |
| Discovery | New mandatory `server/discover` RPC advertises versions, capabilities, identity. | |
| Server-to-client notifications | HTTP GET stream and `resources/subscribe` replaced by `subscriptions/listen`, a single long-lived POST-response stream the client opts into (`toolsListChanged`, `promptsListChanged`, `resourcesListChanged`, `resourceSubscriptions`). | Push exists only while a client holds a stream open (see 1.4). |
| Server-initiated requests | Replaced by Multi Round-Trip Requests (MRTR): server returns `resultType: "input_required"` with `inputRequests`; client retries with `inputResponses` (SEP-2322). Covers elicitation, sampling, roots. | Elicitation still works, but always inside a client-initiated call. |
| Resumability | SSE resumability (`Last-Event-ID`) removed; a broken stream loses the in-flight request and the client must re-issue it. | Long work must use Tasks, not a held-open call. |
| Removed | `ping`, `logging/setLevel`, `notifications/roots/list_changed`. | |
| Tasks | Moved out of core into the official extension `io.modelcontextprotocol/tasks`; `tasks/get` polling, new `tasks/update`, `tasks/cancel`; `tasks/list` removed (SEP-2663). | See 1.3. |
| Caching / routing | `ttlMs` and `cacheScope` on list/read results; mandatory `Mcp-Method` / `Mcp-Name` HTTP headers; deterministic tool order recommended. | |
| Auth | `iss` validation per RFC 9207 (SEP-2468); `application_type` required in DCR; client credentials bound to issuer. | |
| **Deprecated** | **Roots, Sampling, Logging** (SEP-2577); HTTP+SSE transport; **Dynamic Client Registration** in favour of Client ID Metadata Documents (CIMD). Minimum twelve-month deprecation window. | Do not build on Sampling. A hub that wants an LLM must call a model API itself. |

### 1.3 Feature-by-feature status

| Feature | Status at 2026-12-18 | Label |
|---|---|---|
| **Streamable HTTP** | The only non-deprecated remote transport; now sessionless. | [C] [2] |
| **Authorization** | Optional. For HTTP, the MCP server is an OAuth 2.1 resource server; MUST implement Protected Resource Metadata (RFC 9728); clients MUST send the RFC 8707 `resource` parameter; servers MUST validate token audience and "MUST NOT accept or transit any other tokens." Stdio servers SHOULD NOT use this flow and take credentials from the environment. | [C] [7] |
| **Client registration** | Priority order: pre-registered, then CIMD, then DCR (deprecated), then ask the user. | [C] [8] |
| **Elicitation** | Still an active client feature; delivered via MRTR. `notifications/elicitation/complete` and `elicitationId` (added in 2025-11-25) were removed. | [C] [1][2] |
| **Tasks** | Official extension. Server returns a durable `taskId` with `ttlMs` and `pollIntervalMs`; states `working`, `input_required`, `completed`, `failed`, `cancelled`; polling is the default, optional `notifications/tasks` via `subscriptions/listen`. | [C] [5] |
| Tasks client support | The community-maintained client matrix shows no host application with Tasks support filled in (only a partial framework entry). | [C] that the matrix says so [10]; real support may be ahead of the matrix |
| Tasks in Claude | Reported generally available in Claude and Claude Code on individual paid plans. | [R] |
| **Events** | Official extension `io.modelcontextprotocol/events`; SEP-3415 Final, extension in **Beta**. Three delivery modes: poll (`events/poll`), push (`events/stream`), webhook (`events/subscribe`, signed HTTPS callbacks). Cursors give at-least-once delivery when the upstream is durable. | [E] [6] |
| Events client support | ChatGPT: webhook mode only, events land "in the subscribed chat" [23]. Claude Code: opt-in beta from 2026-12-15, v2.1.345+, env flag `CLAUDE_CODE_EXPERIMENTAL_MCP_EVENTS=1` [19]. The matrix lists no entry for Claude web/desktop [10]. | [E] |
| **Sampling** | Deprecated. Suggested migration: "integrate directly with LLM provider APIs." | [C] [2] |
| **Resources / subscriptions** | Resources remain; change notices come through `subscriptions/listen` and carry only a URI, no payload. | [C] [4][6] |
| **MCP Apps, Skills over MCP** | Official extensions (inline UI; skill discovery). | [C] [1][10] |
| **Registry** | Official MCP Registry is "currently in preview"; metadata only; "does not support private servers." | [E] [12] |

### 1.4 What MCP still cannot do that a personal hub would want

| Gap | Evidence | Label |
|---|---|---|
| **Reach an idle or disconnected client.** Core notifications "arrive only on an open `subscriptions/listen` stream. A client that isn't connected receives nothing." No cursor, no replay. | Events extension rationale [6] | [C] |
| **Wake a human.** Nothing in the protocol delivers a notification to a person's phone. Events hands an occurrence to "the agent runtime, which decides how to react." | [6] | [C] |
| **Webhook push to a NAT'd client.** Webhook mode needs an HTTPS callback; ChatGPT blocks private addresses for callbacks. | [6][23] | [C] |
| **Cross-client identity.** `clientInfo` is self-reported (SHOULD). Identity is whatever the authorization server asserts per connection; no primitive says two hosts belong to the same person. | [2][7]; absence of feature | [C] for the mechanism, [U] for the absence claim |
| **Shared memory semantics.** No standard memory or task-queue schema; each server defines its own tools. | Absence of feature | [U] |
| **Borrowing the client's model.** Sampling is deprecated. | [2] | [C] |
| **Private-server discovery.** Official registry excludes private servers. | [12] | [C] |

### 1.5 SDK maturity

| SDK | Tier | Notes | Label |
|---|---|---|---|
| TypeScript, Python, C#, Go, Rust, Ruby, Swift | Tier 1 | Listed on the official SDK page. "SDKs adopt new protocol revisions on their own schedules." | [C] [11] |
| Java | Tier 2 | | [C] [11] |
| PHP, Kotlin | Tier 3 | | [C] [11] |
| 2026-07-28 at launch | TypeScript, Python, Go, C# supported it at release; Rust in beta. | [C] [3] |
| Python `mcp` 2.x | v2.0.0 stable; later 2.x releases (2.3.0 reported in October 2026); serves earlier revisions from the same server; v1 to v2 has breaking changes. | [R] (PyPI and docs seen as excerpts only) [27] |
| TypeScript v2 | Split packages (`@modelcontextprotocol/server`, `/client`). Excerpts disagree on whether v2 is stable or still tagged beta/alpha; v1.x to receive fixes for at least six months after v2 ships. | [R], conflicting [28] |
| Swift SDK | Tier 1, relevant if a native iOS client is ever wanted. | [C] [11] |

### 1.6 Security issues and mitigations

| Issue | What it is | Mitigation | Label |
|---|---|---|---|
| **Confused deputy** | An MCP *proxy* using one static client ID upstream plus dynamic registration downstream lets an attacker skip consent via an existing consent cookie. | Per-client consent stored server-side, exact-match redirect URIs, single-use `state`, CSRF and anti-framing on the consent page. | [C] [9] |
| **Token passthrough** | Server accepts tokens not issued for it and forwards them downstream. | "MCP servers MUST NOT accept any tokens that were not explicitly issued for the MCP server." Validate audience. | [C] [7][9] |
| **State handle hijacking** (replaces session hijacking) | Guessable or unbound handles. | Random handles, bound server-side to the authenticated principal; "MUST NOT treat possession of a state handle as authentication." | [C] [9] |
| **SSRF during OAuth discovery** | Malicious server points metadata URLs at internal addresses. | HTTPS only, block private ranges, validate redirects. Also applies to authorization servers fetching CIMD documents. | [C] [9] |
| **Local server compromise** | Malicious startup commands; DNS rebinding against localhost HTTP servers. | Prefer stdio; for local HTTP "require an authorization token" or use unix sockets. | [C] [9] |
| **Mix-up attacks** | Attacker-controlled authorization server captures a code. | `iss` validation (RFC 9207). | [C] [7][9] |
| **Localhost redirect impersonation** | Any local process can claim a CIMD client's loopback redirect. | Show redirect host on the consent screen, warn on loopback-only clients. | [C] [9] |
| **Scope inflation** | Broad tokens raise blast radius. | Minimal initial scopes, step-up via `WWW-Authenticate`. | [C] [9] |
| **Tool poisoning** | Hidden instructions in tool descriptions/metadata. Listed as MCP03:2025 in the OWASP MCP Top 10, which is in "Phase 3 (Beta Release and Pilot Testing)". | Spec: tool annotations "should be considered untrusted, unless obtained from a trusted server." Community guidance: pin hashes of approved tool definitions, scan descriptions, disable auto-approval for untrusted servers. | [C] for OWASP listing and spec wording [1][24]; [R] for the mitigations list [25][26] |
| **Rug pull** | Server changes tool definitions after approval. | Same as above; re-approve on definition change. | [R] [25][26] |
| **Prompt injection through content** | Event payloads and tool results "come from external systems and can carry prompt injection." | Treat as untrusted data; minimal payloads; authorization re-checked on follow-up calls. | [C] [6] |

**What this means for a single-user hub.**
Facts: MCP is now a stateless request/response protocol; long-running work has a standard shape (Tasks) and server-originated events have a beta shape (Events), but host support for both is uneven and neither wakes a person. Sampling is on its way out. The hosted assistants each restrict which auth modes they accept (section 3).
Inference: the stateless revision suits a hub well, because the durable state already lives in the hub's own database and a task table maps directly onto the Tasks lifecycle. The hub should expose plain tools that work without any extension (submit task, get task, read digest) and treat Tasks and Events as optional accelerators. Because the hub is first-party and single-user, the classic third-party risks (tool poisoning by the server, confused deputy) mostly invert: the realistic threat is *content* the hub stores (web clippings, emails, agent output) being replayed into another assistant as instructions, so stored text should be returned as clearly delimited data. A human-notification channel must come from outside MCP (section 4).

---

## 2. Agent-to-agent and adjacent protocols

| Protocol | What it standardises | Governance and status | Adoption evidence | Label |
|---|---|---|---|---|
| **A2A (Agent2Agent)** | Agent discovery (agent cards), task hand-off and results between agents across vendors. | v1.0 "first stable specification" shipped March 2026 (multi-protocol bindings, version negotiation, multi-tenancy, signed agent cards). Became an Agentic AI Foundation (AAIF, under the Linux Foundation) hosted project on 2026-08-17. | "More than 150 organizations"; production use cited in supply chain, financial services, mobile platforms. | [C] [29] |
| **ACP — Agent Communication Protocol** (IBM) | Agent-to-agent messaging. | Merged into A2A in August 2025. No longer a separate choice. | | [C] [29] |
| **ACP — Agent Client Protocol** (Zed) | Editor-to-coding-agent protocol; JSON-RPC over stdio, editor launches the agent as a subprocess. | v1 stable; v2 Draft July 2026, Preview November 2026. Jointly governed by Zed and JetBrains under an interim model, "working toward transitioning to an independent foundation." Remote (WebSocket/HTTP) transports not in v2 Preview; a working group is drafting them. | Editors: Zed, JetBrains IDEs, Neovim, Emacs, VS Code extensions. Agents: Claude (via Agent SDK adapter), Codex CLI, Gemini CLI, GitHub Copilot CLI, Cursor, OpenCode and others. | [C] [32] |
| **AG-UI** | Event stream between an agent backend and a user-facing front end. | Open protocol led by CopilotKit; no foundation found. Thoughtworks Radar lists it at "Trial" and questions the need for a separate UI layer. | Framework integrations (LangGraph, CrewAI, LlamaIndex, Microsoft Agent Framework and others); usage figures are self-reported. | [R] [33] |
| **ANP (Agent Network Protocol)** | Decentralised agent identity and discovery on the open web. | Discussed in a W3C *Community Group* (not a standards-track working group); no W3C Recommendation. | Roughly 180 participants from about 56 organisations; sparse 2026 activity. | [R] [35] |
| **AGNTCY** | Infrastructure for multi-agent systems (directory, identity, observability). | Donated by Cisco to the Linux Foundation in July 2025; positioned as interoperable with A2A and MCP. | Membership figures are vendor-reported. | [R] [34] |
| **AAIF** (context) | Foundation, not a protocol. | Formed December 2025 with MCP, goose and AGENTS.md as founding projects; A2A joined August 2026. | Platinum members reported to include the major cloud and model vendors. | [C] for A2A joining [29]; [R] for the rest [31] |

Observations:

- **[C]** AAIF frames A2A and MCP as complementary: MCP for "how agents connect to tools, data sources, and services," A2A for how agents "communicate with each other." [29]
- **[U]** No evidence was found this session that the consumer chat products in scope (ChatGPT, claude.ai) can act as A2A clients toward a user-supplied endpoint; their documented extension point is MCP. This is an absence-of-evidence statement and was not exhaustively checked.
- **[C]** Agent Client Protocol is local-only today (stdio). [32]

**What this means for a single-user hub.**
Facts: A2A is real, stable and well-governed; the other candidates are either merged into it (IBM ACP), editor-specific (Zed ACP), front-end-specific (AG-UI), or early (ANP, AGNTCY).
Inference: for one person coordinating assistants that all already speak MCP, A2A solves problems the hub does not have: discovering unknown agents, negotiating capabilities across organisations, multi-tenant trust. Every participant here is known in advance and owned by the same user. A task table exposed through MCP tools covers the same hand-off need with far less surface area. The one protocol worth keeping in view is Agent Client Protocol, and only if the hub later wants to *drive* local coding agents programmatically from one place; today that is equally achievable by spawning the agents' own CLIs. None of the others changes a decision for this project in late 2026.

---

## 3. Reaching a private home server from cloud-hosted assistants

### 3.1 What the assistants require

| Requirement | Claude (claude.ai, desktop, mobile) | ChatGPT | Label |
|---|---|---|---|
| Where the connection originates | "Claude connects to the server from Anthropic's infrastructure, so make sure that Claude can reach it from the public internet on port 443." Applies to custom connectors by URL on every surface. | "ChatGPT connects to remote MCP servers." | [C] [14][22] |
| Plans for custom servers | Free (one connector), Pro, Max, Ultra, Team, Enterprise. | Help centre: custom MCP connections "available for ChatGPT Business and Enterprise/Edu customers on ChatGPT web." Third parties report read-only access on individual paid plans. | [C] [14][22]; individual-plan claim is [R] |
| Adding from mobile | Not stated in the pages read. | "No - web only" for connecting; use on mobile after connecting is not stated. | [C] [22] |
| Auth modes | OAuth (CIMD, DCR, or own client), **static request headers** (API key / bearer) on all plans, or none. No `client_credentials` grant. | OAuth, no authentication, or mixed. Static credentials for OAuth, CIMD, or DCR. **No bearer/API-key header mode listed.** | [C] [14][15][20] |
| OAuth callback | `https://claude.ai/api/mcp/auth_callback`; Claude Code uses a loopback redirect. | Not captured. | [C] [15] |
| Strictness worth knowing | 401 required to start sign-in; only the first `authorization_servers` entry is used; discovery/token endpoints must answer within 10 s; the authorization server must also be reachable from Anthropic's egress range. | Tools lacking `readOnlyHint` are treated as write actions and need confirmation. | [C] [15][20] |
| Egress IPs | Published fixed ranges (`160.79.104.0/21`, `153.61.208.0/20`); shared by all customers, "don't use them as your only access control." | Not captured. | [C] [17] |
| Vendor tunnel for private servers | **MCP tunnels**: Claude Enterprise only for claude.ai; research preview on the developer platform. Not available to individual plans. Uses `cloudflared` plus an Anthropic proxy inside the network. | **Secure MCP Tunnel**: `tunnel-client` runs next to the server, "opens an outbound HTTPS path to OpenAI, pulls queued MCP work"; needs a Platform organisation, a runtime API key, and association with the ChatGPT workspace. Limits: 600 requests/min, 10 MiB, 120 s deadline. Plan eligibility for individual accounts not stated. | [C] [14][16][21]; tunnel component detail for Claude is [R] |

Local agents are different: **[C]** Claude Code is a native client (it uses a loopback OAuth redirect on the user's machine), and Claude Desktop can run a local MCP server as a desktop extension "on your own computer." [14][15] **[U]** It follows that both can reach a tailnet-only address from a machine that is on the tailnet; this was not tested this session.

### 3.2 Options compared

| Option | Does the home server accept connections that originate on the public internet? | Who terminates TLS | Auth available | Cost | Maintenance | Failure modes | Labels |
|---|---|---|---|---|---|---|---|
| **Tailscale Serve** (tailnet-only) | No. Only tailnet devices. | The device (Let's Encrypt cert for the ts.net name). | Tailnet ACLs; identity headers (`Tailscale-User-Login`) injected for user devices, **not** for tagged devices. | Free on the Personal plan (reported: 6 users). | Lowest. | Cloud assistants cannot reach it at all. | [C] [37]; plan detail [R] [39] |
| **Tailscale Funnel** | **Yes.** Public internet reaches the service through Tailscale relays. No router port is opened. | The device: relays "do not decrypt the traffic." Public DNS points at the relay, hiding the home IP. | **None provided.** No identity headers on Funnel traffic; the application must do OAuth or bearer itself. | All plans; still labelled beta; "non-configurable bandwidth limits." Ports 443, 8443, 10000 only; ts.net names only. | Low, **but on macOS Funnel is supported only by the open-source `tailscaled` variant, not the App Store or Standalone app.** | Relay outage; Let's Encrypt rate limits; the whole HTTP surface of the app is internet-facing, so any pre-auth bug is exposed. | [E] [36]; macOS limitation [C] [38] |
| **Cloudflare Tunnel + Access** | Yes, but only requests Cloudflare forwards. `cloudflared` makes outbound-only connections; firewall can "block all inbound traffic." | Cloudflare's edge (it can see plaintext) — [U], standard for proxied hostnames, not stated on the page read. | **Managed OAuth**: Access becomes an OAuth 2.0 authorization server (RFC 8414/9728 discovery, DCR, needs RFC 8707 clients); origin validates `Cf-Access-Jwt-Assertion`. **Service tokens** (`CF-Access-Client-Id` / `CF-Access-Client-Secret`) for non-interactive callers. | Free tier availability of managed OAuth not stated on the page read; requires a domain on Cloudflare [U]. | Medium: a daemon, DNS, Access policies, JWT validation in the app. | Cloudflare outage; misconfigured policy exposes the origin; managed OAuth "requires a human user." | [C] [41][42][43] |
| **Cloud relay with a pull mailbox** (e.g. a serverless worker) | **No.** The home server only makes outbound HTTPS requests to the relay. | The relay provider. | Relay implements OAuth for assistants (e.g. Cloudflare's `workers-oauth-provider`, reported at v1 with 2026-07-28 support) and a separate secret for the home poller. | Workers Free: 100,000 requests/day, 10 ms CPU per invocation; SQLite-backed Durable Objects, D1 (5 GB), Queues (10,000 ops/day, 24 h retention) all have free allowances. Paid: USD 5/month. | Highest: you write and operate a second small service and its auth. | Polling latency; relay holds a copy of whatever digests it serves; free-tier daily limits hard-fail; relay compromise exposes the mailbox but not the home machine. | [C] for pricing [44]; [R] for the OAuth library version [45]; the pattern itself is design inference |
| **ngrok-style tunnel** | Yes, through the vendor edge. | Vendor edge. | Vendor OAuth / traffic policy; app-level auth. | Free tier reported: 1 endpoint, 1 GB/month outbound, one assigned dev domain; excerpts conflict on session limits and interstitial pages. | Low to medium. | Free-tier limits and interstitial page can break non-browser clients; vendor sees plaintext. | [R] [46] |
| **Vendor tunnels** (OpenAI Secure MCP Tunnel; Anthropic MCP tunnels) | No inbound; outbound-only agent. | Vendor. | Platform RBAC and API key (OpenAI); optional mTLS. | OpenAI: needs a Platform organisation; ChatGPT-side plan eligibility unclear. Anthropic: Enterprise or research preview only. | Low once running; one more daemon per vendor. | Vendor-specific; Anthropic's "may modify or discontinue" caveat reported; does not solve the other vendor. | [C] [16][21]; caveat [R] |

### 3.3 Which pattern avoids exposing the home server?

Facts:

- **[C]** Only three rows keep all inbound public traffic away from the home machine: Tailscale Serve (but cloud assistants cannot use it), the pull-mailbox relay, and the vendor tunnels. [14][21][37]
- **[C]** Funnel and Cloudflare Tunnel both avoid opening router ports, yet both deliver internet-originated requests to a process on the home machine. [36][41]
- **[C]** ChatGPT's documented auth modes do not include a static bearer header, so any endpoint ChatGPT talks to must implement OAuth or be unauthenticated. Claude accepts a static header on every plan. [14][20]
- **[C]** Anthropic's vendor tunnel is not available on individual plans. [16]

Inference:

- The hard rule as written ("never open router ports") is satisfied by Funnel and Cloudflare Tunnel in the literal sense, but not in spirit if the intent is "nothing on the internet can send bytes to a process on the production host." Whoever owns the rule needs to say which reading applies.
- The pull-mailbox relay is the only vendor-neutral option that meets the strict reading *and* serves both assistants. The price is that the relay stores, in a third-party cloud, exactly the data the assistants are allowed to read (submitted tasks and published digests). That is not a new exposure in kind, since the assistant vendors see the same data anyway, but it is a second copy to protect. Keeping the relay's contents minimal (short digests, references instead of full memory) bounds the damage.
- The relay cannot give cloud assistants live, arbitrary queries against the home database without becoming a tunnel. "Submit tasks and read digests" fits a mailbox; "search all my memory interactively" does not.
- A hybrid is possible without design commitment: local agents use Tailscale Serve directly; cloud assistants use the relay; OpenAI's tunnel could replace the relay for ChatGPT only, if the account type is eligible.
- Latency: polling every N seconds adds up to N seconds per hop. A home-initiated long-lived connection to the relay would cut that but is, functionally, a tunnel you maintain yourself.

**What this means for a single-user hub.**
Fact: consumer cloud assistants connect from vendor infrastructure and need a public HTTPS endpoint or a vendor tunnel; Tailscale alone cannot satisfy them. Fact: Funnel is not available on the macOS GUI variants of Tailscale. Inference: decide the strictness of the no-exposure rule first, because it selects between "tunnel plus strong app-level OAuth" and "relay plus mailbox"; then check ChatGPT plan eligibility, since it determines whether ChatGPT can be a client at all.

---

## 4. Phone entry points and notifications independent of any assistant vendor

### 4.1 Input paths

| Path | How it works | Reliability | Voice capture | Cost | Privacy | Labels |
|---|---|---|---|---|---|---|
| **iOS Shortcuts to HTTPS over Tailscale** | "Get Contents of URL" supports POST/PUT/PATCH with a JSON, form or file body. Tailscale ships Shortcuts actions (connect, exit-node control; needs Tailscale 1.36+, iOS 15+). Triggers: Action Button, Siri phrase, share sheet, widget. | Depends on the VPN being up; a "connect" action can precede the request. Forum reports of header and nested-JSON quirks in the URL action. Requests with untrusted certificates fail, which is not an issue for a publicly trusted ts.net certificate. | System dictation into a text variable; quality is Apple's on-device dictation. No audio file unless you record and upload one. | Free. | Stays on device and tailnet; nothing passes through a third party. | Apple and Tailscale docs seen as excerpts: [R] [40][51]; dictation and trigger details [U] |
| **Custom App Intents / native app** | Your own app exposes intents to Siri and Shortcuts. | Highest control. | Could record audio and upload. | Apple Developer Program fee; app upkeep. | Fully private. | [U] |
| **Telegram bot** | `getUpdates` long polling is initiated by the bot, so no inbound endpoint is needed; webhooks are the alternative and are mutually exclusive. Updates are kept "not … longer than 24 hours." Voice notes arrive as `Voice` objects with a `file_id`. Bot API 10.5 (2026-11-22). | Very good; works from any network without VPN. Downtime over 24 h loses queued updates. | Records real audio; the hub must transcribe it (local model or an API). | Free. | Bot chats pass through and are readable by Telegram [U]. Bot token is a bearer secret. | [C] [47] |
| **Claude Code channels (Telegram, Discord, iMessage)** | Official plugins push chat messages into a *running* Claude Code session; sender allowlist by pairing. "Events only arrive while the session is open." | Research preview; flags and protocol "may change." Channel servers that negotiate revision 2026-07-28 are not registered on the newer client runtime. | Text. | Included in individual paid plans. | iMessage plugin needs Full Disk Access to read the Messages database. Vendor-dependent by definition. | [E] [18] |
| **Signal** | No official bot API found; `signal-cli` is an unofficial client with a JSON-RPC daemon mode. | Unofficial clients can break on protocol changes [U]. | Voice notes as attachments [U]. | Free; needs a phone number. | End-to-end encrypted [U]. | [R] [52] |
| **WhatsApp Cloud API** | Webhook endpoint "must have a valid TLS or SSL digital security certificate"; self-signed not supported. Reported to require public reachability. | Platform-grade, but onboarding is business-oriented. | Audio messages [U]. | Per-message pricing since July 2025, with further 2026 changes reported. | Meta processes messages. Needs a public endpoint, so it conflicts with the no-exposure rule unless fronted by a relay. | [R] [53] |
| **Email-in** | Hub polls a mailbox over IMAP (outbound only), or a mail-routing service triggers a serverless function. | Robust and universal; latency of polling. | Voice memo as attachment. | Free with an existing mailbox. | Mail provider sees content; sender spoofing must be handled (allowlist plus a secret tag). | [U] |
| **PWA over Tailscale** | A web app served via Tailscale Serve, added to the Home Screen. | Needs VPN up. | Browser microphone APIs or the keyboard's dictation key [U]. | Free. | Fully private. | [U] |

### 4.2 Notification paths

| Path | How it works | Cost | Privacy | Caveats | Labels |
|---|---|---|---|---|---|
| **ntfy (self-hosted)** | Hub publishes to its own ntfy server. For timely iOS delivery, set `upstream-base-url` to the public instance: "The request from your server to the upstream server contains only the message ID" plus a topic hash; the phone then fetches the content from *your* server. Without it, delivery "can take hours." Access control via users, ACLs and tokens; `deny-all` default for private instances. | Free. | Content stays on your server; the public instance learns only that something happened. | The lock-screen shows "New message" until the app fetches content, which requires the phone to reach your server (so the VPN must be up). | [C] [48]; last point is inference |
| **Pushover** | Hub POSTs to Pushover's API; their app receives it. | USD 4.99 one-time per platform; 10,000 messages per application per month free. | Message content transits Pushover. | Simple and dependable; supports priorities. | [R] [49] |
| **APNs directly** | Requires your own app and an Apple developer membership. | Annual fee. | Apple transports the payload. | Most work. | [U] |
| **Web Push to a Home Screen PWA** | Supported since iOS/iPadOS 16.4 for Home Screen web apps only; permission prompt only after a user gesture inside the installed app. Declarative Web Push (no service worker required) from 18.4. | Free. | Encrypted push payload via Apple's push service [U]. | Not available in a normal Safari tab. Whether subscription works smoothly on a tailnet-only origin was not tested. | [R] [50] |
| **Telegram bot message** | Bot sends a message; Telegram's own push delivers it. | Free. | Telegram sees content. | Works without VPN; same channel as input. | [C] for the API [47] |
| **Assistant-native** (ChatGPT event-triggered tasks, Claude mobile) | Vendor decides whether and how to notify. | Plan-dependent. | Vendor sees content. | Vendor-dependent, so outside this section's requirement. | [E] [23] |

**What this means for a single-user hub.**
Facts: Telegram long polling and Shortcuts-over-Tailscale both work without any inbound endpoint; ntfy can deliver prompt iOS notifications while keeping content on the home server; Web Push on iOS requires a Home Screen install.
Inference: two paths cover most needs with little upkeep. (1) A Shortcut on the Action Button that dictates and POSTs to the hub is the most private capture path and has no third party, at the cost of needing the VPN connected. (2) A Telegram bot is the most forgiving path (works anywhere, real audio, replies and notifications in one place) at the cost of Telegram reading the content. For notifications, ntfy with upstream poll forwarding is the privacy-preserving choice and Pushover the low-effort one. Voice quality is a trade-off between free on-device dictation (text only, no audio retained) and recorded audio that the 8 GB host must transcribe, which competes with coding agents for memory.

---

## 5. Local automation and always-on operation on macOS

### 5.1 launchd agents versus daemons

| Property | LaunchAgent | LaunchDaemon | Label |
|---|---|---|---|
| Context | Runs "on behalf of a particular user"; loaded into a user session; default session type is Aqua (GUI). | System context, no UI. | [R] (Apple TN2083 excerpt) [55] |
| Starts without anyone logged in | No: a LaunchAgent "is not loaded and will not fire when no console user is logged in." | Yes, at boot. | [R] |
| Run as a specific user | Always the session user; `UserName` "is ignored" for agents. | `UserName` key applies only in the privileged system domain. | [C] [54] |
| `KeepAlive` | True keeps the job running; "implicitly implies RunAtLoad"; fast-exiting jobs are throttled. | Same. | [C] [54] |
| Throttle | "by default, jobs will not be spawned more than once every 10 seconds" (`ThrottleInterval`). | Same. | [C] [54] |
| `ProcessType` | "If left unspecified, the system will apply light resource limits to the job, throttling its CPU usage and I/O bandwidth." | Same. | [C] [54] |
| Keychain | User's login keychain, once unlocked by login. | Runs as root by default and uses the System keychain; cannot prompt. | [R] [56] |

### 5.2 Staying awake, reboot and power loss

| Topic | Finding | Label |
|---|---|---|
| `caffeinate -s` | Prevents system sleep; "valid only when system is running on AC power." `-i` prevents idle sleep. Assertions last as long as the wrapped utility runs. | [C] [54] |
| `pmset` | `sleep 0` disables the system sleep timer; `autorestart` is "automatic restart on power loss"; `autorestartatconnect` exists in the man page; `pmset -g assertions` lists who is holding the machine awake. | [C] [54] |
| Power-loss restart on Apple silicon | Forum reports are mixed: the setting fails for some desktop models and OS versions; a normal shutdown followed by power removal does not trigger auto-start. | [R] [62] |
| Laptop specifics | A MacBook rides through short outages on battery; closing the lid sleeps the machine unless an external display is attached. | [U] |
| FileVault | With FileVault on, the pre-boot unlock screen blocks unattended start-up; reports say turning it off lets the Mac reach the login window with networking up. Automatic login is unavailable while FileVault is on. | [R] [62]; auto-login point [U] |
| Tailscale after reboot | App Store and Standalone variants: "Run before login: no." Only open-source `tailscaled` runs before login; it is also the only variant that can be a Tailscale SSH server or use Funnel, and it has no auto-update or MDM support. | [C] [38] |

Inference (reboot chain): if the hub runs as a LaunchAgent and Tailscale is a GUI variant, then after any reboot *nothing is reachable until someone logs in at the console*, because neither the VPN nor the agent starts. With FileVault on, the machine does not even reach the login window unattended. The combinations that recover on their own are: (a) FileVault off plus automatic login, keeping agents and the GUI Tailscale app; or (b) LaunchDaemons plus `tailscaled`, which works before login but moves secrets out of the login keychain and gives up the GUI client. Each has a security cost (disk unencrypted at rest, or more root-level plumbing). A reboot-recovery test is the only way to know which state the machine is actually in.

### 5.3 TCC and keychain for background processes

- **[C]** TCC prompts are attributed to the launching application: for one official plugin, "The prompt names whichever app launched Bun, such as Terminal, iTerm, or your IDE," and without Full Disk Access "the server exits immediately with `authorization denied`." [18]
- **[R]** Background jobs cannot display consent prompts; "user interaction not allowed" errors are typical outside a GUI session, and unlocking a login keychain from an SSH-only session is reported unreliable on recent macOS. Apple's guidance in forum replies is that daemons be granted access to the keychain items they need in advance. [56]
- **[U]** A coding agent that stores its login in the user's login keychain may fail when started by launchd before login or over SSH; token-in-environment or file-based credentials avoid this at the cost of a secret on disk. Not verified for any specific agent this session.
- **[U]** Granting Full Disk Access to an interpreter (python, node, bun) grants it to every script that interpreter runs.

### 5.4 SQLite on APFS

| Topic | Finding | Label |
|---|---|---|
| WAL benefits | Readers and writers do not block each other; fewer fsyncs; "significantly faster in most scenarios." | [C] [57] |
| WAL constraints | "does not work over a network filesystem"; all processes on one host; long-running readers can stop checkpoints and let the WAL grow. | [C] [57] |
| Durability in WAL | `synchronous=FULL` syncs the WAL on every commit. With `NORMAL` the commit sync is skipped, and transactions "might rollback following a power failure or hard reset." | [C] [57] |
| File copy hazard | The `-wal` file "is part of the persistent state of the database"; copying the main file without it can lose committed data or corrupt the copy. | [C] [57] |
| Safe backup | The Online Backup API copies a live database; "the source database does not need to be locked for the duration of the copy." External file copy risks a corrupt backup if power fails mid-copy. | [C] [58] |
| macOS fsync | `PRAGMA fullfsync` (uses `F_FULLFSYNC`) defaults to off; Apple's documentation is quoted as requiring `F_FULLFSYNC` for power-loss guarantees; one analysis claims Apple's bundled SQLite substitutes `F_BARRIERFSYNC`. Some language drivers set `synchronous=NORMAL` in WAL mode by default. | [R] [59] |
| Litestream | Streams SQLite changes to object storage or local files as a separate process; v0.5.x "Actively maintained." The page read does not claim production readiness or list backends. | [C] [60] |
| `VACUUM INTO` | Produces a compacted consistent copy in one statement. | [U] |

Lightweight backup targets (all inference; costs not verified): a nightly Backup-API snapshot copied to the personal laptop over the tailnet (free, no third party, but both machines are in one home); an object-storage bucket via Litestream or a scheduled upload (off-site, small monthly cost, needs client-side encryption for privacy); an external disk (cheap, manual). The disk on the host is reported 86 % full in the project notes, so snapshot retention needs a cap.

### 5.5 Memory budget on 8 GB

- **[R]** The official troubleshooting page for one coding agent is reported to warn when a session's heap passes 2.5 GB and to recommend restart-and-resume; many issue reports describe sessions growing to several GB or more over long runs, with some versions worse than others. [61]
- **[U]** A small Python or Node HTTP service with SQLite typically idles in the tens to low hundreds of MB.

Inference: on 8 GB, with an existing production service already resident, the safe operating assumption is **one coding-agent session at a time**, started on demand and exited when its task finishes, never left running for days. Two concurrent sessions are plausible only for short tasks and with swap pressure monitored. Local speech-to-text or embedding models compete for the same memory and should be scheduled, not resident. A watchdog that records resident memory per process and kills runaway agent sessions is cheap insurance for the production service sharing the machine.

**What this means for a single-user hub.**
Facts: LaunchAgents and the GUI Tailscale variants do not run before login; `caffeinate -s` only holds on AC power; WAL plus the Backup API is the documented safe pattern; file-copying a live WAL database is not.
Inference: the largest operational risk is not uptime while running but **recovery after a reboot**, which the current style of setup (user LaunchAgent plus GUI VPN) cannot do unattended. That, the keychain/TCC behaviour of headless agents, and the memory ceiling are the three things to test on the real machine before relying on it.

---

## 6. Work / personal isolation (brief)

Facts:

- **[C]** A tailnet-only service (Tailscale Serve) is unreachable from any device that is not a member of the tailnet. [37]
- **[C]** A public relay or tunnel endpoint is reachable from anywhere, so its isolation rests entirely on authentication. [14][36]
- **[C]** Organisations can centrally restrict which connectors, channels and extensions their managed assistant accounts may use (for example, channels are blocked on Team and Enterprise until an Owner enables them; custom connectors on those plans are added by an Owner). [14][18]
- **[C]** Vendor egress IPs are shared by all customers and cannot distinguish a personal from a work account. [17]

Practical patterns (inference):

| Pattern | What it guarantees | What it does not |
|---|---|---|
| **No tailnet membership** for the employer laptop; no personal SSH keys or hub tokens on it. | The work device has no network path and no credential to the hub's private surface. | Says nothing about a public relay. |
| **Separate identities end to end**: personal assistant accounts only; the hub's authorization server allowlists exactly one personal identity and (with CIMD) the specific client IDs expected; never add the hub as a connector in a work account. | A work-account assistant cannot obtain a token even if someone pastes the URL. | Depends on the user never authenticating the work client with the personal identity. |
| **No hub tooling on the work machine**: no MCP config entry, no Shortcut, no bot token. | Removes accidental paths (an agent on the work laptop "helpfully" saving context to the hub). | |
| **One-way manual export**: if anything moves from work to personal, the user retypes or pastes non-restricted text by hand into a personal device; the hub offers no ingest endpoint reachable from work. | Every transfer is a deliberate human act that the employer's policy can govern. | Cannot stop a human from pasting restricted data. |
| **Defer to employer controls**: DLP, managed browser, and managed assistant settings stay authoritative. | Enforcement that the personal side cannot provide. | |

**What this means for a single-user hub.**
Fact: network isolation is absolute only for the tailnet-only surface. Inference: a "guarantee" cannot be produced from the personal side alone; it is the sum of (a) no path, (b) no credential, and (c) the employer's own controls. Adding any public endpoint for cloud assistants (section 3) weakens (a) to "authentication only," so the identity allowlist on that endpoint becomes the control that matters. Keeping work data out is also a content rule for the hub itself: it should have no tool whose purpose is to ingest from a work context.

---

## Open questions (not resolved by this research)

1. Does the no-exposure rule forbid internet-originated requests reaching the host through a tunnel, or only opened router ports?
2. Can the ChatGPT account in use add a custom MCP server at all, and is OpenAI's Secure MCP Tunnel available to it?
3. Which hosts actually implement Tasks today? The community matrix is empty for host applications while press reports say Claude supports it.
4. Is TypeScript SDK v2 stable? Sources conflict; Python v2 looks settled.
5. Does the always-on machine currently have FileVault on, automatic login off, and a GUI Tailscale variant? If so it cannot recover from a reboot unattended.
6. How do the coding agents in use store credentials when started headless (keychain versus file or environment)?
7. Does iOS Web Push subscription work cleanly for a PWA whose origin is reachable only over the tailnet?
8. Does Cloudflare Access managed OAuth support CIMD, and is it on the free tier? The page read mentions DCR only and no plan.

---

## References

Accessed 2026-12-18 unless noted. *(excerpt only)* = seen only as a search-result excerpt; not used for [C] claims.

1. MCP Specification 2026-07-28 — https://modelcontextprotocol.io/specification/2026-07-28
2. MCP 2026-07-28 Key Changes — https://modelcontextprotocol.io/specification/2026-07-28/changelog
3. MCP blog, "The 2026-07-28 MCP Specification" — https://blog.modelcontextprotocol.io/posts/2026-07-28/
4. MCP Subscriptions pattern — https://modelcontextprotocol.io/specification/2026-07-28/basic/patterns/subscriptions
5. MCP Tasks extension — https://modelcontextprotocol.io/extensions/tasks/overview
6. MCP Events extension — https://modelcontextprotocol.io/extensions/events/overview
7. MCP Authorization — https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization
8. MCP Client Registration — https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization/client-registration
9. MCP Security Best Practices — https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/security_best_practices
10. MCP Extension Support Matrix — https://modelcontextprotocol.io/extensions/client-matrix
11. MCP SDKs — https://modelcontextprotocol.io/docs/2026-07-28/sdk
12. The MCP Registry — https://modelcontextprotocol.io/registry/about
13. "Bringing MCP 2026-07-28 to Claude" — https://claude.com/blog/bringing-mcp-2026-07-28-to-claude
14. Claude docs, "Add a connector that isn't in the directory" — https://claude.com/docs/connectors/custom/add-unlisted
15. Claude docs, "Authentication for connectors" — https://claude.com/docs/connectors/building/authentication
16. Claude platform docs, "MCP tunnels" — https://platform.claude.com/docs/en/agents-and-tools/mcp-tunnels/overview
17. Claude platform docs, "IP addresses" — https://platform.claude.com/docs/en/api/ip-addresses
18. Claude Code docs, "Push events into a running session with channels" — https://code.claude.com/docs/en/channels
19. Claude changelog, "MCP event subscriptions in Claude Code" (2026-12-15) — https://claude.com/changelog/mcp-event-subscriptions-in-claude-code
20. OpenAI docs, "ChatGPT Developer mode" — https://developers.openai.com/api/docs/guides/developer-mode
21. OpenAI docs, "Secure MCP Tunnel" — https://developers.openai.com/api/docs/guides/secure-mcp-tunnels
22. OpenAI Help Center, "Developer mode and MCP apps in ChatGPT" — https://help.openai.com/en/articles/12584461-developer-mode-and-mcp-apps-in-chatgpt
23. OpenAI docs, "MCP Events" — https://developers.openai.com/plugins/build/mcp-events
24. OWASP MCP Top 10 — https://owasp.org/www-project-mcp-top-10/
25. OWASP MCP Security Cheat Sheet *(excerpt only)* — https://cheatsheetseries.owasp.org/cheatsheets/MCP_Security_Cheat_Sheet
26. Cloud Security Alliance, "MCP Tool Poisoning and Rug Pull Attacks" *(excerpt only)* — https://labs.cloudsecurityalliance.org/research-rb/csa-whitepaper-mcp-security-tool-poisoning-20260506-csa-styl/
27. MCP Python SDK, "What's new in v2" and PyPI *(excerpt only)* — https://py.sdk.modelcontextprotocol.io/whats-new/ , https://pypi.org/project/mcp/
28. MCP TypeScript SDK v2 docs and SDK betas post *(excerpt only)* — https://ts.sdk.modelcontextprotocol.io/v2/ , https://blog.modelcontextprotocol.io/posts/sdk-betas-2026-07-28/
29. AAIF blog, "A2A joins AAIF" (2026-08-17) — https://aaif.io/blog/a2a-joins-aaif
30. Linux Foundation press release on A2A's first year *(excerpt only)* — https://www.linuxfoundation.org/press/a2a-protocol-surpasses-150-organizations-lands-in-major-cloud-platforms-and-sees-enterprise-production-use-in-first-year
31. Linux Foundation press release on the formation of AAIF *(excerpt only)* — https://www.linuxfoundation.org/press/linux-foundation-announces-the-formation-of-the-agentic-ai-foundation
32. Agent Client Protocol documentation — https://agentclientprotocol.com/llms-full.txt
33. AG-UI README and Thoughtworks Technology Radar entry *(excerpt only)* — https://raw.githubusercontent.com/ag-ui-protocol/ag-ui/HEAD/README.md , https://www.thoughtworks.com/en-de/radar/platforms/ag-ui-protocol
34. Linux Foundation press release on AGNTCY *(excerpt only)* — https://www.linuxfoundation.org/press/linux-foundation-welcomes-the-agntcy-project-to-standardize-open-multi-agent-system-infrastructure-and-break-down-ai-agent-silos
35. W3C AI Agent Protocol Community Group *(excerpt only)* — https://www.w3.org/groups/cg/agentprotocol
36. Tailscale Funnel — https://tailscale.com/kb/1223/funnel
37. Tailscale Serve — https://tailscale.com/kb/1312/serve
38. Tailscale, macOS client variants (comparison table; fetched and parsed directly) — https://tailscale.com/kb/1065/macos-variants
39. Tailscale free plans *(excerpt only)* — https://tailscale.com/docs/account/manage-plans/free-plans-discounts
40. Tailscale macOS and iOS shortcuts *(excerpt only)* — https://tailscale.com/kb/1233/mac-ios-shortcuts
41. Cloudflare Tunnel — https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/
42. Cloudflare Access managed OAuth — https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/managed-oauth/
43. Cloudflare Access service tokens — https://developers.cloudflare.com/cloudflare-one/access-controls/service-credentials/service-tokens/
44. Cloudflare Workers pricing — https://developers.cloudflare.com/workers/platform/pricing/
45. Cloudflare changelog, workers-oauth-provider v1 *(excerpt only)* — https://developers.cloudflare.com/changelog/post/2026-10-01-workers-oauth-provider-1x/
46. ngrok free plan limits *(excerpt only)* — https://ngrok.com/docs/pricing-limits/free-plan-limits
47. Telegram Bot API — https://core.telegram.org/bots/api
48. ntfy configuration — https://docs.ntfy.sh/config/
49. Pushover pricing and limits *(excerpt only)* — https://pushover.net/pricing , https://support.pushover.net/i12-message-size-and-frequency-limitations
50. WebKit, "Web Push for Web Apps on iOS and iPadOS" and "Meet Declarative Web Push" *(excerpt only)* — https://webkit.org/blog/13878/web-push-for-web-apps-on-ios-and-ipados/ , https://webkit.org/blog/16535/meet-declarative-web-push/
51. Apple Shortcuts User Guide, "Request your first API" *(excerpt only)* — https://support.apple.com/guide/shortcuts/apd58d46713f/ios
52. signal-cli *(excerpt only)* — https://github.com/AsamK/signal-cli
53. Meta, WhatsApp webhook endpoint and pricing docs *(excerpt only)* — https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/create-webhook-endpoint , https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing
54. `launchd.plist(5)`, `caffeinate(8)`, `pmset(1)` manual pages, read locally on macOS 27.2.1 (build 26B131)
55. Apple Technical Note TN2083 *(excerpt only)* — https://developer.apple.com/library/content/technotes/tn2083/_index.html
56. Apple Developer Forums threads on daemons and keychains *(excerpt only)* — https://developer.apple.com/forums/thread/656000 , https://developer.apple.com/forums/thread/685967 , https://developer.apple.com/forums/thread/717135
57. SQLite, Write-Ahead Logging — https://sqlite.org/wal.html
58. SQLite, Online Backup API — https://sqlite.org/backup.html
59. SQLite forum and third-party analysis of fsync on macOS *(excerpt only)* — https://sqlite.org/forum/info/b94afa45dda82aae8cbf49f9d511a00b332870fc926cba18954acd889bbfb7cd , https://www.agwa.name/blog/post/sqlite_durability
60. Litestream — https://litestream.io/
61. Claude Code troubleshooting and community issue reports on memory *(excerpt only)* — https://code.claude.com/docs/en/troubleshooting
62. Apple Support Community and other forum threads on restart after power failure *(excerpt only)* — https://discussions.apple.com/thread/253682124 , https://discussions.apple.com/thread/255886644
