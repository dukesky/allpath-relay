#!/bin/bash
# Restrict the assistant's SSH key on the always-on machine to the monitoring gate. Run from the dev machine.
#   ./install-on-air.sh            show what would change (changes nothing)
#   ./install-on-air.sh --apply    install the gate and rewrite the one authorized_keys line
# Undo:  ssh "$AIR" 'cp -p ~/.ssh/authorized_keys.bak-relay ~/.ssh/authorized_keys'
#
# Settings come from the environment, or from private/air.env at the repository root (not published):
#   AIR        user@host of the always-on machine
#   MUSE_FP    SHA256 fingerprint of the assistant's key: the one line that gets restricted
#   OWNER_FP   SHA256 fingerprint of the owner's own key: must stay exactly as it is
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
CONF="$HERE/../../private/air.env"
if [ -f "$CONF" ]; then . "$CONF"; fi
: "${AIR:?set AIR=user@host}" "${MUSE_FP:?set MUSE_FP}" "${OWNER_FP:?set OWNER_FP}"
FP="$MUSE_FP"
OWN="$OWNER_FP"
MODE="${1:---dry-run}"

if [ "$MODE" = "--apply" ]; then
  ssh -o BatchMode=yes "$AIR" 'mkdir -p ~/bin && cat > ~/bin/muse-ops-gate.tmp && chmod 700 ~/bin/muse-ops-gate.tmp \
    && /usr/bin/python3 -c "import ast,sys; ast.parse(open(sys.argv[1]).read())" ~/bin/muse-ops-gate.tmp \
    && mv ~/bin/muse-ops-gate.tmp ~/bin/muse-ops-gate && echo "gate installed"' < "$HERE/muse-ops-gate"
fi

ssh -o BatchMode=yes "$AIR" /usr/bin/python3 - "$FP" "$OWN" "$MODE" <<'PY'
import os, shutil, subprocess, sys, tempfile
fp, own, mode = sys.argv[1], sys.argv[2], sys.argv[3]
path = os.path.expanduser("~/.ssh/authorized_keys")
prefix = 'restrict,command="/usr/bin/python3 %s/bin/muse-ops-gate" ' % os.path.expanduser("~")

def fingerprint(line):
    with tempfile.NamedTemporaryFile("w", suffix=".pub") as t:
        t.write(line + "\n"); t.flush()
        p = subprocess.run(["/usr/bin/ssh-keygen", "-lf", t.name], capture_output=True, text=True)
        return p.stdout.split()[1] if p.returncode == 0 and p.stdout else None

lines = open(path).read().splitlines()
out, changed, own_seen = [], 0, 0
for line in lines:
    f = fingerprint(line) if line.strip() and not line.startswith("#") else None
    if f == own:
        own_seen += 1
    if f == fp and not line.startswith("restrict,"):
        out.append(prefix + line); changed += 1
    else:
        out.append(line)
shown = lambda l: " ".join(w if len(w) < 60 else w[:12] + "…" for w in l.split(" "))
print("lines: %d   owner's key present: %d   Muse key lines to restrict: %d" % (len(lines), own_seen, changed))
for a, b in zip(lines, out):
    if a != b:
        print("  before: " + shown(a)); print("  after:  " + shown(b))
if own_seen != 1:
    sys.exit("stop: the owner's own key was not found exactly once; nothing changed")
if mode != "--apply":
    print("dry run: nothing changed"); sys.exit(0)
if not changed:
    print("already restricted: nothing changed"); sys.exit(0)
if not os.path.exists(os.path.expanduser("~/bin/muse-ops-gate")):
    sys.exit("stop: gate script missing; nothing changed")
shutil.copy2(path, path + ".bak-relay")
tmp = path + ".new"
with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as fh:
    fh.write("\n".join(out) + "\n")
after = [fingerprint(l) for l in out if l.strip()]
if sorted(x for x in after if x) != sorted(x for x in (fingerprint(l) for l in lines if l.strip()) if x):
    os.remove(tmp); sys.exit("stop: keys would differ after the edit; nothing changed")
os.replace(tmp, path)
print("authorized_keys updated; backup at ~/.ssh/authorized_keys.bak-relay")
PY

if [ "$MODE" = "--apply" ]; then
  echo "== a fresh login with the owner's key still works? =="
  ssh -o BatchMode=yes -o ControlMaster=no "$AIR" 'echo yes'
  echo "== the gate, run on the Air as it will be for Muse =="
  ssh -o BatchMode=yes "$AIR" 'SSH_ORIGINAL_COMMAND="cat ~/Projects/allpath-trading-agent/.env" /usr/bin/python3 ~/bin/muse-ops-gate; echo "(exit $?)"; SSH_ORIGINAL_COMMAND="quick-check" /usr/bin/python3 ~/bin/muse-ops-gate | cut -c1-160 | head -12'
fi
