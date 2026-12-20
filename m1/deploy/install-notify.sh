#!/bin/bash
# Put relay's Telegram notifier (relay/notify.py) on the always-on machine: one per-user launchd agent, started
# inside deploy/notify.sb (outbound 443 and DNS only; relay's app folder readable, its data folder writable).
#   ./install-notify.sh            show what is there and what would change (changes nothing)
#   ./install-notify.sh --apply    copy relay's code and the profile, write the agent, start it if the token is ready
#
# What it touches on the host: ~/relay/app/relay (code, replaced, exactly as install-on-air.sh does),
# ~/relay/app/notify.sb, ~/relay/data/notify and ~/relay/data/tmp (created, mode 700), and
# ~/Library/LaunchAgents/com.allpath.relay-notify.plist. It never reads, copies or prints the bot token, and it does
# not start the agent unless the token file exists, is owned by the user and has mode 600.
# Needs install-on-air.sh to have run first (it uses that config: ~/relay/app/config.json).
#
# Settings: private/air.env at the repository root (not published) or the environment:
#   AIR          user@host of the always-on machine
#
# Uninstall, on the host:
#   launchctl bootout gui/$(id -u)/com.allpath.relay-notify
#   rm ~/Library/LaunchAgents/com.allpath.relay-notify.plist
#   rm -rf ~/relay/data/notify      # pairing, offset, callback key, logs (and the token file if it is kept there)
#   and revoke the token in BotFather (/revoke) if the bot is not wanted any more.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
CONF="$ROOT/private/air.env"
if [ -f "$CONF" ]; then . "$CONF"; fi
: "${AIR:?set AIR=user@host}"
MODE="${1:---dry-run}"
case "$MODE" in --dry-run|--apply) ;; *) echo "usage: $0 [--apply]" >&2; exit 64;; esac

if [ "$MODE" = "--apply" ]; then
  tar -C "$ROOT/m1" --exclude '__pycache__' -cf - relay deploy/notify.sb | ssh -o BatchMode=yes "$AIR" '
    set -e; umask 077
    if [ ! -f ~/relay/app/config.json ]; then
      echo "relay is not installed there: run install-on-air.sh --apply first"; exit 3
    fi
    mkdir -p ~/relay/data/notify ~/relay/data/tmp; chmod 700 ~/relay/data/notify ~/relay/data/tmp
    rm -rf ~/relay/app.new && mkdir ~/relay/app.new && tar -C ~/relay/app.new -xf -
    /usr/bin/python3 -c "import ast,glob,sys; [ast.parse(open(f).read()) for f in glob.glob(sys.argv[1])]" \
      "$HOME/relay/app.new/relay/*.py"
    rm -rf ~/relay/app/relay.old; [ -d ~/relay/app/relay ] && mv ~/relay/app/relay ~/relay/app/relay.old
    mv ~/relay/app.new/relay ~/relay/app/relay; rm -rf ~/relay/app/relay.old
    mv ~/relay/app.new/deploy/notify.sb ~/relay/app/notify.sb; chmod 600 ~/relay/app/notify.sb
    rm -rf ~/relay/app.new
    echo "relay code and notify.sb installed"'
fi

ssh -o BatchMode=yes "$AIR" /usr/bin/python3 - "$MODE" <<'PY'
import os, plistlib, subprocess, sys, time
mode = sys.argv[1]
home = os.path.expanduser("~")
app, data = home + "/relay/app", home + "/relay/data"
label = "com.allpath.relay-notify"
plist = home + "/Library/LaunchAgents/" + label + ".plist"
boot = "import sys; sys.path.insert(0, sys.argv.pop(1)); from relay.notify import main; sys.exit(main())"
uid = os.getuid()

for d in ("relay/app/relay/notify.py", "relay/app/notify.sb", "relay/app/config.json", "relay/data/notify",
          "Library/LaunchAgents/" + label + ".plist"):
    print("%-48s %s" % ("~/" + d, "present" if os.path.exists(os.path.join(home, d)) else "absent"))
loaded = subprocess.run(["/bin/launchctl", "print", "gui/%d/%s" % (uid, label)], capture_output=True).returncode == 0
print("%-48s %s" % ("launchd agent " + label, "loaded" if loaded else "not loaded"))

if not os.path.exists(app + "/relay/notify.py"):
    print("notifier code: not installed yet%s" % ("" if mode == "--apply" else "; --apply would install it"))
    sys.exit(0 if mode != "--apply" else 3)

check = subprocess.run(["/usr/bin/python3", "-I", "-B", "-c", boot, app, "check", "--config", app + "/config.json"],
                       capture_output=True, text=True, cwd=data, env={"PATH": "/usr/bin:/bin", "HOME": data})
paths = dict(line.split(None, 1) for line in check.stdout.splitlines() if line.startswith(("state_dir", "token_file")))
token_file, state_dir = paths.get("token_file", "?"), paths.get("state_dir", "?")
token_ok = check.returncode == 0
print(check.stdout.strip())
if not token_ok:
    print("token: " + check.stderr.strip().replace("relay.notify: ", ""))
if not (state_dir + "/").startswith(data + "/"):
    print("refused: notify.state_dir must be inside %s, the only folder the sandbox lets it write" % data)
    sys.exit(3)

args = ["/usr/bin/sandbox-exec", "-f", app + "/notify.sb", "-D", "APP=" + app, "-D", "DATA=" + data,
        "-D", "TOKEN=" + token_file, "/usr/bin/python3", "-I", "-B", "-c", boot, app, "run",
        "--config", app + "/config.json"]
agent = {"Label": label, "ProgramArguments": args, "WorkingDirectory": data,
         "EnvironmentVariables": {"PATH": "/usr/bin:/bin", "HOME": data, "TMPDIR": data + "/tmp",
                                  "LANG": "en_US.UTF-8", "PYTHONDONTWRITEBYTECODE": "1"},
         "RunAtLoad": True, "KeepAlive": True, "ThrottleInterval": 30, "ProcessType": "Background",
         "StandardOutPath": state_dir + "/notify.out.log", "StandardErrorPath": state_dir + "/notify.log"}
new = plistlib.dumps(agent)
old = open(plist, "rb").read() if os.path.exists(plist) else None
if mode != "--apply":
    print("agent file: %s" % ("unchanged" if old == new else "would be written"))
    print("would %s" % ("start it" if token_ok else "NOT start it until the token file is ready (see above)"))
    sys.exit(0)

os.makedirs(os.path.dirname(plist), exist_ok=True)
with open(plist + ".tmp", "wb") as fh:
    fh.write(new)
os.chmod(plist + ".tmp", 0o600)
os.replace(plist + ".tmp", plist)
print("agent file: written")
if not token_ok:
    if loaded:
        subprocess.run(["/bin/launchctl", "bootout", "gui/%d/%s" % (uid, label)])
    print("""
NOT started: the token file is not ready. On this machine, as this user:
  1. umask 077; mkdir -p %s
  2. cat > %s        (paste the token from BotFather, press Enter, then Ctrl-D; nothing is echoed to a log)
  3. chmod 600 %s
  4. run install-notify.sh --apply again from the dev machine""" % (os.path.dirname(token_file), token_file,
                                                                     token_file))
    sys.exit(0)
if loaded:
    subprocess.run(["/bin/launchctl", "bootout", "gui/%d/%s" % (uid, label)], check=False)
    time.sleep(2)
r = subprocess.run(["/bin/launchctl", "bootstrap", "gui/%d" % uid, plist], capture_output=True, text=True)
print("agent: %s" % ("started" if r.returncode == 0 else "launchctl bootstrap failed: " + r.stderr.strip()))
print("logs: %s/notify.log" % state_dir)
print("to pair, on this machine: cd ~/relay/app && /usr/bin/python3 -m relay.notify pair --config config.json")
PY
