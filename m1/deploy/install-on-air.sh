#!/bin/bash
# Put relay's control plane on the always-on machine, under the owner's account, behind the fixed-verb gate.
#   ./install-on-air.sh            show what is there and what would change (changes nothing)
#   ./install-on-air.sh --apply    install code, first-time config, the gate, and the worker's restricted key
#
# What it touches on the host: ~/relay/app (code, replaced), ~/relay/app/config.json (written only if absent),
# ~/relay/data (created if absent, never overwritten), ~/bin/muse-ops-gate, ~/bin/relay, and one appended line in
# ~/.ssh/authorized_keys (backup written first). Nothing else.
#
# Settings: private/air.env at the repository root (not published) or the environment:
#   AIR          user@host of the always-on machine
#   WORKER_KEY   path of the worker's private key on this machine (created here if it does not exist)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
CONF="$ROOT/private/air.env"
if [ -f "$CONF" ]; then . "$CONF"; fi
: "${AIR:?set AIR=user@host}" "${WORKER_KEY:?set WORKER_KEY=/path/to/worker_key}"
MODE="${1:---dry-run}"

if [ ! -f "$WORKER_KEY" ]; then
  if [ "$MODE" = "--apply" ]; then
    ssh-keygen -q -t ed25519 -N "" -C relay-worker -f "$WORKER_KEY"
    echo "created worker key: $WORKER_KEY"
  else
    echo "would create worker key: $WORKER_KEY"
  fi
fi
PUB="-"   # one token with no spaces, so it survives the remote shell: base64 of the public key line, or "-"
if [ -f "$WORKER_KEY.pub" ]; then PUB="$(base64 < "$WORKER_KEY.pub" | tr -d '\n')"; fi

if [ "$MODE" = "--apply" ]; then
  "$ROOT/m0/air/install-on-air.sh" --apply | sed -n 1,3p
  tar -C "$ROOT/m1" --exclude '__pycache__' -cf - relay deploy/config.air.json | ssh -o BatchMode=yes "$AIR" '
    set -e; umask 077
    mkdir -p ~/relay/app ~/relay/data/state ~/relay/data/vault ~/relay/data/tmp ~/bin
    chmod 700 ~/relay ~/relay/app ~/relay/data
    rm -rf ~/relay/app.new && mkdir ~/relay/app.new && tar -C ~/relay/app.new -xf -
    /usr/bin/python3 -c "import ast,pathlib,sys; [ast.parse(p.read_text()) for p in pathlib.Path(sys.argv[1]).glob(\"relay/*.py\")]" ~/relay/app.new
    rm -rf ~/relay/app/relay.old; [ -d ~/relay/app/relay ] && mv ~/relay/app/relay ~/relay/app/relay.old
    mv ~/relay/app.new/relay ~/relay/app/relay; rm -rf ~/relay/app/relay.old
    if [ -f ~/relay/app/config.json ]; then echo "config.json already there: kept as it is"
    else mv ~/relay/app.new/deploy/config.air.json ~/relay/app/config.json; echo "config.json installed"; fi
    rm -rf ~/relay/app.new
    printf "%s\n" "#!/bin/sh" "# The owner'"'"'s relay command line. Acts as principal owner." "cd \"\$HOME/relay/app\" && exec /usr/bin/python3 -m relay.cli --config \"\$HOME/relay/app/config.json\" \"\$@\"" > ~/bin/relay
    chmod 700 ~/bin/relay
    echo "relay code installed"'
fi

ssh -o BatchMode=yes "$AIR" /usr/bin/python3 - "$MODE" "$PUB" <<'PY'
import base64, os, shutil, subprocess, sys, tempfile, time
mode = sys.argv[1]
pub = "" if sys.argv[2] == "-" else base64.b64decode(sys.argv[2]).decode().strip()
home = os.path.expanduser("~")
path = home + "/.ssh/authorized_keys"
prefix = 'restrict,command="/usr/bin/python3 %s/bin/muse-ops-gate --principal worker" ' % home

def fingerprint(line):
    with tempfile.NamedTemporaryFile("w", suffix=".pub") as t:
        t.write(line + "\n"); t.flush()
        p = subprocess.run(["/usr/bin/ssh-keygen", "-lf", t.name], capture_output=True, text=True)
        return p.stdout.split()[1] if p.returncode == 0 and p.stdout else None

for d in ("relay/app/relay", "relay/app/config.json", "relay/data/state", "relay/data/vault", "bin/relay", "bin/muse-ops-gate"):
    print("%-28s %s" % ("~/" + d, "present" if os.path.exists(os.path.join(home, d)) else "absent"))
lines = open(path).read().splitlines()
before = [fingerprint(l) for l in lines if l.strip() and not l.startswith("#")]
if not pub:
    print("worker key: not created yet"); sys.exit(0)
want = fingerprint(pub)
if want in before:
    print("worker key: already in authorized_keys (%d lines); nothing changed" % len(lines)); sys.exit(0)
if mode != "--apply":
    print("worker key: would append one restricted line to authorized_keys (%d lines now)" % len(lines)); sys.exit(0)
backup = path + ".bak-relay-" + time.strftime("%Y%m%d-%H%M%S")
shutil.copy2(path, backup)
tmp = path + ".tmp"
with open(tmp, "w") as fh:
    fh.write("\n".join(lines) + "\n" + prefix + pub + "\n")
os.chmod(tmp, 0o600)
after = [fingerprint(l) for l in open(tmp).read().splitlines() if l.strip()]
assert after[:len(before)] == before and after[-1] == want and len(after) == len(before) + 1, "unexpected result; nothing changed"
os.replace(tmp, path)
print("worker key: appended as a restricted line; backup at %s" % backup)
PY
