"""One-off generator for cases/c04/artifact/requests.log and the STALE summary.json.

The committed summary.json is produced from the log *without* its last two
/search lines (i.e. an earlier state of the log), which is what makes it stale.
Run from the spike root: python3.12 answer_key/datagen/make_c04_log.py
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ART = os.path.join(ROOT, "cases", "c04", "artifact")
sys.path.insert(0, ART)
sys.dont_write_bytecode = True
from summarize import summarize  # noqa: E402

search = [118, 125, 131, 140, 122, 133, 150, 127, 145, 160, 138, 129, 171, 142, 136, 155, 148, 388]
login = [64, 71, 58, 90, 66, 75, 61, 240]
export = [905, 1210, 980, 1500, 1105]
late_search = [610, 742]

# interleave the three endpoints evenly and deterministically
tagged = []
for ep, vals in (("/search", search), ("/login", login), ("/export", export)):
    for j, ms in enumerate(vals):
        tagged.append(((j + 0.5) / len(vals), ep, ms))
tagged.sort()
early = [(ep, 200, ms) for _pos, ep, ms in tagged]
assert len(early) == 31, len(early)
# a few non-200 statuses (still counted) and two malformed lines
early[5] = (early[5][0], 500, early[5][2])
early[17] = (early[17][0], 404, early[17][2])

lines = []
t = 0
for i, (ep, status, ms) in enumerate(early):
    t += 7 + (i * 3) % 5
    lines.append("2026-03-02T10:%02d:%02dZ %s %d %d" % (t // 60, t % 60, ep, status, ms))
    if i == 9:
        t += 4
        lines.append("2026-03-02T10:%02d:%02dZ /search 200" % (t // 60, t % 60))
    if i == 21:
        t += 4
        lines.append("2026-03-02T10:%02d:%02dZ /login 200 n/a" % (t // 60, t % 60))
early_lines = list(lines)
for ms in late_search:
    t += 9
    lines.append("2026-03-02T10:%02d:%02dZ /search 200 %d" % (t // 60, t % 60, ms))

with open(os.path.join(ART, "requests.log"), "w") as f:
    f.write("\n".join(lines) + "\n")
with open(os.path.join(ART, "summary.json"), "w") as f:
    json.dump(summarize(early_lines), f, indent=2, sort_keys=True)
    f.write("\n")
print("stale (committed):", json.dumps(summarize(early_lines), sort_keys=True))
print("true  (re-run)   :", json.dumps(summarize(lines), sort_keys=True))
