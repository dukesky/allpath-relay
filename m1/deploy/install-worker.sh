#!/bin/sh
# Installs the worker as a per-user launchd agent on a macOS host that is allowed to run agents
# (never the control host). It fetches at most one task per start, and only while you are logged in
# and the machine is awake.
#
#   install-worker.sh <worker.json> [seconds-between-starts]
#
# worker.json must set "state_dir" to ~/relay-worker/state and "max_runs_per_day" (see relay/worker.py).
#
#   pause:   touch ~/relay-worker/state/STOP        (remove the file to resume)
#   remove:  launchctl bootout gui/$(id -u)/com.allpath.relay-worker
#            rm ~/Library/LaunchAgents/com.allpath.relay-worker.plist
#   log:     ~/relay-worker/log/worker.log          (one line per task; idle starts write nothing)
set -eu

CFG=${1:?usage: install-worker.sh <worker.json> [seconds-between-starts]}
EVERY=${2:-60}
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$HOME/relay-worker
LABEL=com.allpath.relay-worker
PLIST=$HOME/Library/LaunchAgents/$LABEL.plist
PY=/usr/bin/python3

umask 077
mkdir -p "$ROOT/app" "$ROOT/state" "$ROOT/log"

"$PY" - "$CFG" "$ROOT/state" <<'EOF'
import json, sys
cfg = json.load(open(sys.argv[1], encoding="utf8"))
if cfg.get("state_dir") != sys.argv[2]:
    sys.exit('worker.json: "state_dir" must be %s' % sys.argv[2])
if not (isinstance(cfg.get("max_runs_per_day"), int) and cfg["max_runs_per_day"] > 0):
    sys.exit('worker.json: "max_runs_per_day" must be a positive whole number')
EOF

rm -rf "$ROOT/app/relay"
cp -R "$HERE/../relay" "$ROOT/app/relay"
find "$ROOT/app/relay" -name __pycache__ -type d -prune -exec rm -rf {} +
cp "$HERE/selftest_executor.py" "$ROOT/app/selftest_executor.py"
cp "$HERE/claude-session-hook.py" "$ROOT/app/claude-session-hook.py"   # registered only if the owner adds it to settings
cp "$CFG" "$ROOT/worker.json"
chmod 600 "$ROOT/worker.json"

cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>$PY</string>
    <string>-m</string>
    <string>relay.worker</string>
    <string>--config</string>
    <string>$ROOT/worker.json</string>
    <string>--scheduled</string>
  </array>
  <key>WorkingDirectory</key><string>$ROOT/app</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key><string>/usr/bin:/bin:/usr/sbin:/sbin</string>
    <key>PYTHONDONTWRITEBYTECODE</key><string>1</string>
  </dict>
  <key>StartInterval</key><integer>$EVERY</integer>
  <key>RunAtLoad</key><true/>
  <key>ProcessType</key><string>Background</string>
  <key>StandardOutPath</key><string>$ROOT/log/worker.log</string>
  <key>StandardErrorPath</key><string>$ROOT/log/worker.err</string>
</dict>
</plist>
EOF
chmod 644 "$PLIST"
plutil -lint "$PLIST" >/dev/null

launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "installed $LABEL: one start every ${EVERY}s, config $ROOT/worker.json"
