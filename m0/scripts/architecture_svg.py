"""Generates docs/architecture.svg: the architecture drawn on a ledger page."""
import sys

W, H = 1320, 884
PAPER, CARD = "#F2F6EC", "#FCFDF9"
RULE_H, RULE_V = "#DCE6D6", "#C4574A"
INK, SOFT = "#1B2A28", "#55645F"
PATH, AGENT = "#1F4FA3", "#E2EAF9"
RED = "#B3392C"
SERIF = "'Iowan Old Style', 'Palatino Linotype', Palatino, Georgia, serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace"
SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"

o = []
a = o.append


def text(x, y, s, size=13, fill=INK, anchor="start", weight=None, style=None, family=SERIF):
    w = f' font-weight="{weight}"' if weight else ""
    st = f' font-style="{style}"' if style else ""
    a(f'<text x="{x}" y="{y}" font-family="{family}" font-size="{size}" fill="{fill}" text-anchor="{anchor}"{w}{st}>{s}</text>')


def rich(x, y, parts, size=13.5):
    """One line made of (text, kind) runs; kind is 'b', 'm' (a command) or ''."""
    spans = []
    for s, k in parts:
        if k == "b":
            spans.append(f'<tspan font-weight="700">{s}</tspan>')
        elif k == "m":
            spans.append(f'<tspan font-family="{MONO}" font-size="{size - 1}">{s}</tspan>')
        else:
            spans.append(f'<tspan>{s}</tspan>')
    a(f'<text x="{x}" y="{y}" font-family="{SERIF}" font-size="{size}" fill="{INK}" xml:space="preserve">{"".join(spans)}</text>')


def card(x, y, w, h, dashed=False, agent=False):
    d = ' stroke-dasharray="6 4"' if dashed else ""
    fill, stroke = (AGENT, PATH) if agent else (CARD, INK)
    a(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="4" fill="{fill}" stroke="{stroke}" stroke-width="1.5"{d}/>')


def line(pts, color=INK, width=1.5, arrow=True, both=False):
    d = "M" + " L".join(f"{x},{y}" for x, y in pts)
    mid = "p" if color == PATH else "k"
    m = f' marker-end="url(#{mid})"' if arrow else ""
    if both:
        m += f' marker-start="url(#{mid})"'
    a(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linejoin="round"{m}/>')


def step(x, y, n, r=11.5):
    a(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{PATH}" stroke="{PAPER}" stroke-width="3"/>')
    text(x, y + 4.5, str(n), size=13, fill="#FFFFFF", anchor="middle", weight="700", family=SANS)


def badge(x, y, letter):
    a(f'<rect x="{x - 11}" y="{y - 11}" width="22" height="22" rx="5" fill="{RED}" stroke="{PAPER}" stroke-width="3"/>')
    text(x, y + 4.5, letter, size=13, fill="#FFFFFF", anchor="middle", weight="700", family=SANS)


def verb(x, y, s):
    text(x, y, s, size=12.5, anchor="middle", family=MONO)


a(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-labelledby="t d">')
a('<title id="t">allpath-relay: one request through four layers</title>')
a('<desc id="d">Four layers drawn as columns on a ledger page. Layer 1 is the human. Layer 2 is the entry point: an assistant in a vendor cloud that files requests and reads results back but never approves. Layer 3 is the control plane on an always-on machine: an SSH gate, triage, a ledger and a vault of rules, sandboxed and without network. Layer 4 is execution on another machine: a worker pulls one task through its own restricted key and starts an unmodified vendor agent such as Claude Code. A numbered path shows the eight steps of one request and a list underneath says how each step is carried. The human acts in three places: talking to the assistant, deciding and approving from a terminal with their own key, and pasting hand-off cards into a research chat.</desc>')
a(f'<defs>'
  f'<marker id="p" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="5.5" markerHeight="5.5" orient="auto-start-reverse"><path d="M0,0.5 L10,5 L0,9.5 z" fill="{PATH}"/></marker>'
  f'<marker id="k" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0.5 L10,5 L0,9.5 z" fill="{INK}"/></marker>'
  f'</defs>')

# the page
a(f'<rect width="{W}" height="{H}" rx="10" fill="{PAPER}"/>')
for y in range(196, 700, 32):
    a(f'<line x1="24" y1="{y}" x2="{W - 24}" y2="{y}" stroke="{RULE_H}" stroke-width="1"/>')

Y0, Y1 = 206, 328            # main row of cards
TOP, BOT = 238, 296          # the two lanes of the loop

# column rules (double, like a ledger), broken where a gate stands
for x, gaps in {190: [], 480: [(Y0 - 4, Y1 + 4)], 920: [(Y0 - 4, Y1 + 4)]}.items():
    segs, y0 = [], 70
    for g0, g1 in gaps:
        segs.append((y0, g0))
        y0 = g1
    segs.append((y0, 706))
    for s0, s1 in segs:
        for dx in (-2, 2):
            a(f'<line x1="{x + dx}" y1="{s0}" x2="{x + dx}" y2="{s1}" stroke="{RULE_V}" stroke-width="1"/>')

# title and key
text(32, 48, "One request through four layers", size=27, weight="700")
a(f'<rect x="{W - 492}" y="31" width="30" height="18" rx="3" fill="{AGENT}" stroke="{PATH}" stroke-width="1.5"/>')
text(W - 454, 45, "an agent that does the work", size=13.5, style="italic", fill=SOFT)
a(f'<rect x="{W - 222}" y="31" width="30" height="18" rx="3" fill="{CARD}" stroke="{INK}" stroke-width="1.5" stroke-dasharray="6 4"/>')
text(W - 184, 45, "designed, not yet run", size=13.5, style="italic", fill=SOFT)

# column heads
heads = [
    (36, "Human", ["you: speak, decide,", "approve"]),
    (206, "Entry point", ["an assistant in a vendor's cloud;", "files, asks, reads back, never approves"]),
    (496, "Control plane", ["your always-on machine: the ledger and your rules;", "sandboxed, no network, runs no agent"]),
    (936, "Execution", ["another machine of yours: vendor agents,", "unmodified; pulls its work, nothing reaches in"]),
]
for i, (x, h, subs) in enumerate(heads):
    text(x, 88, f"Layer {i + 1}", size=12, weight="600", fill=RED, family=SANS)
    text(x, 111, h, size=19, weight="700")
    for j, s in enumerate(subs):
        text(x, 131 + j * 17, s, size=13.5, style="italic", fill=SOFT)
for y in (164, 168):
    a(f'<line x1="24" y1="{y}" x2="{W - 24}" y2="{y}" stroke="{INK}" stroke-width="1"/>')

# quiet connections first
line([(620, Y1), (620, 414)], both=True)
line([(760, 414), (760, Y1)])
line([(710, Y1), (710, 590), (166, 590)], both=True)
line([(101, Y1), (101, 560)], arrow=False)
line([(101, 620), (101, 671), (230, 671)], both=True)
line([(1110, Y1), (1110, 382)], arrow=False)
line([(1015, 382), (1252, 382)], arrow=False)
for x in (1015, 1142, 1252):
    line([(x, 382), (x, 420)])

# layer 1: the human
card(36, Y0, 130, Y1 - Y0)
a(f'<circle cx="101" cy="{Y0 + 30}" r="10" fill="none" stroke="{INK}" stroke-width="2"/>')
a(f'<path d="M81,{Y0 + 66} a20,19 0 0 1 40,0" fill="none" stroke="{INK}" stroke-width="2" stroke-linecap="round"/>')
text(101, Y0 + 93, "You", size=19, weight="700", anchor="middle")
text(101, Y0 + 111, "say it once", size=13, style="italic", fill=SOFT, anchor="middle")
card(36, 560, 130, 60)
text(101, 586, "Your terminal", size=16, weight="700", anchor="middle")
text(101, 605, "your own key", size=12.5, style="italic", fill=SOFT, anchor="middle")

# layer 2: entry
card(240, Y0, 140, Y1 - Y0)
text(310, 262, "Assistant", size=19, weight="700", anchor="middle")
text(310, 284, "voice or chat", size=13, style="italic", fill=SOFT, anchor="middle")
card(232, 644, 196, 56, dashed=True, agent=True)
text(330, 668, "Research chat", size=16, weight="700", anchor="middle")
text(330, 687, "works from a card you paste", size=12.5, style="italic", fill=SOFT, anchor="middle")

# layer 3: control plane
card(580, Y0, 220, Y1 - Y0)
text(622, 236, "Triage", size=19, weight="700")
for i, s in enumerate(["records the request in the ledger,", "picks project, agent and tier,", "holds whatever needs you"]):
    text(598, 264 + i * 19, s, size=13.5)
card(540, 414, 160, 66)
text(620, 442, "Ledger", size=17, weight="700", anchor="middle")
text(620, 462, "hash-chained event log", size=12.5, style="italic", fill=SOFT, anchor="middle")
card(720, 414, 160, 66)
text(800, 442, "Vault", size=17, weight="700", anchor="middle")
text(800, 462, "your rules, as Markdown", size=12.5, style="italic", fill=SOFT, anchor="middle")

# layer 4: execution
card(1020, Y0, 180, Y1 - Y0)
text(1110, 262, "Worker", size=19, weight="700", anchor="middle")
text(1110, 284, "starts one agent, then reports", size=13, style="italic", fill=SOFT, anchor="middle")
card(950, 420, 130, 48, agent=True)
text(1015, 449, "Claude Code", size=15, weight="700", anchor="middle")
card(1092, 420, 100, 48, dashed=True, agent=True)
text(1142, 449, "Codex CLI", size=15, weight="700", anchor="middle")
card(1204, 420, 96, 48)
text(1252, 449, "Stand-in", size=15, weight="700", anchor="middle")
text(1071, 488, "the agents that do the work", size=13, style="italic", fill=SOFT, anchor="middle")
text(1252, 488, "for tests", size=13, style="italic", fill=SOFT, anchor="middle")

# the two gates: doorways in the column rules
for x, who, n in ((480, "assistant's key", "six commands"), (920, "worker's key", "two commands, pull only")):
    a(f'<rect x="{x - 13}" y="{Y0 - 4}" width="26" height="{Y1 - Y0 + 8}" rx="3" fill="{INK}"/>')
    a(f'<rect x="{x - 72}" y="340" width="144" height="40" fill="{PAPER}"/>')
    text(x, 356, who, size=13.5, weight="700", anchor="middle")
    text(x, 373, n, size=12.5, style="italic", fill=SOFT, anchor="middle")
    a(f'<rect x="{x - 34}" y="{Y0 - 26}" width="68" height="18" fill="{PAPER}"/>')
    text(x, Y0 - 12, "SSH gate", size=13, weight="700", anchor="middle")

# the loop, in one colour
for seg in ([(166, TOP), (238, TOP)], [(380, TOP), (465, TOP)], [(493, TOP), (578, TOP)],
            [(800, TOP), (905, TOP)], [(933, TOP), (1018, TOP)],
            [(1020, BOT), (935, BOT)], [(907, BOT), (802, BOT)],
            [(580, BOT), (495, BOT)], [(467, BOT), (382, BOT)], [(240, BOT), (168, BOT)]):
    line(seg, color=PATH, width=3)
line([(1150, Y1), (1150, 355)], color=PATH, width=3, arrow=False)

step(203, TOP, 1); text(203, TOP - 18, "speaks", size=13, style="italic", anchor="middle")
step(422, TOP, 2); verb(422, TOP - 18, "submit")
step(598, 231, 3)
step(852, TOP, 4); verb(852, TOP - 18, "worker-next")
step(1150, 355, 5); text(1168, 360, "runs the agent", size=13, style="italic")
step(852, BOT, 6); verb(852, BOT + 27, "worker-report")
step(422, BOT, 7); verb(422, BOT + 27, "digest")
step(203, BOT, 8); text(203, BOT + 27, "reads back", size=13, style="italic", anchor="middle")

# where the human acts
badge(36, Y0, "A")
badge(36, 560, "B")
badge(232, 644, "C")

# the stamp: every result says how far it was checked
a(f'<g transform="rotate(-7 318 430)"><rect x="250" y="411" width="136" height="38" rx="4" fill="none" stroke="{RED}" stroke-width="2.5"/>'
  f'<text x="318" y="437" font-family="{SERIF}" font-size="19" font-weight="700" fill="{RED}" text-anchor="middle" letter-spacing="2">REPORTED</text></g>')
text(318, 480, "each result says how far it was", size=13, style="italic", fill=SOFT, anchor="middle")
text(318, 497, "checked: reported, reviewed, verified", size=13, style="italic", fill=SOFT, anchor="middle")

# the human's own lane
text(206, 580, "over SSH, with your own key", size=13.5, style="italic")
text(206, 610, "never through the assistant", size=13.5, weight="700")
text(496, 580, "decisions, approvals, rule changes", size=13.5, style="italic")
text(112, 662, "copy, paste", size=13, style="italic")

# the two lists underneath
for y in (716, 720):
    a(f'<line x1="24" y1="{y}" x2="{W - 24}" y2="{y}" stroke="{INK}" stroke-width="1"/>')
text(36, 752, "How the parts talk", size=18, weight="700")
rows = [
    [("You to the assistant: ", "b"), ("voice or text, in its own app", "")],
    [("Assistant to gate: ", "b"), ("SSH, restricted key, ", ""), ("submit", "m")],
    [("Inside triage: ", "b"), ("one sandboxed process, SQLite and files", "")],
    [("Worker to gate: ", "b"), ("SSH, its own key, ", ""), ("worker-next", "m")],
    [("Worker to agent: ", "b"), ("starts the vendor's CLI; brief in, summary out", "")],
    [("Worker to gate: ", "b"), ("SSH; ", ""), ("worker-report", "m"), (" carries the summary", "")],
    [("Assistant to gate: ", "b"), ("SSH; ", ""), ("digest", "m"), (", with labels; pull only", "")],
    [("Assistant to you: ", "b"), ("voice or text", "")],
]
for i, parts in enumerate(rows):
    x = 36 if i < 4 else 470
    y = 782 + (i % 4) * 25
    step(x + 11, y - 5, i + 1, r=10.5)
    rich(x + 32, y, parts)

text(936, 752, "Where the human acts", size=18, weight="700")
acts = [
    ("A", [("Talk to the assistant: ", "b"), ("file a request, hear results", "")]),
    ("B", [("Your terminal: ", "b"), ("decide, approve, confirm rules", "")]),
    ("C", [("Research chat: ", "b"), ("paste the card, return the answer", "")]),
]
for i, (letter, parts) in enumerate(acts):
    y = 782 + i * 25
    badge(947, y - 5, letter)
    rich(968, y, parts)

a("</svg>")
open(sys.argv[1], "w", encoding="utf-8").write("\n".join(o) + "\n")
