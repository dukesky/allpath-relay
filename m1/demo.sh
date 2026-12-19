#!/bin/bash
# One full round trip through the real command-line entry points, in a throwaway folder, with a stand-in executor.
# Usage: ./demo.sh [python]      Nothing outside the throwaway folder is touched; no model and no network is used.
set -euo pipefail
PY="${1:-python3}"
HERE="$(cd "$(dirname "$0")" && pwd)"
D="$(mktemp -d "${TMPDIR:-/tmp}/relay-demo.XXXXXX")"
trap 'rm -rf "$D"' EXIT
cp "$HERE/config.example.json" "$D/config.json"
export PYTHONPATH="$HERE"
owner() { "$PY" -m relay.cli --config "$D/config.json" "$@"; }
as() { local who="$1"; shift; SSH_ORIGINAL_COMMAND="$*" "$PY" -m relay.gate --principal "$who" --config "$D/config.json" || true; }

echo "## owner adds a standing rule and confirms it"
ID=$(owner mem-add --type rule --scope project:sidecar --title "tests go to codex" --body "写测试的活交给 Codex 做交叉检查。" \
      --keywords "测试,tests" --effect '{"executor":"codex"}' | "$PY" -c "import json,sys; print(json.load(sys.stdin)['id'])")
owner mem-confirm "$ID" | tr -d '\n '; echo
echo "## Muse files three things through the restricted entry"
as muse 'submit --text "sidecar: 给解析器补一组测试" --external-id m1'
as muse 'submit --text "kvlab: 调研一下最近的 KV 缓存压缩方法" --external-id m2'
as muse 'submit --text "把昨天说的那个想法记一下" --external-id m3'
echo "## Muse tries something it may not do"
as muse 'cat ~/.ssh/authorized_keys'
echo "## dispatcher pass"
owner tick | tr -d '\n '; echo
echo "## a worker pulls the codex task, runs a stand-in executor, reports back"
BRIEF=$(as worker 'worker-next --executors codex')
TASK=$(echo "$BRIEF" | "$PY" -c "import json,sys; print(json.load(sys.stdin)['brief']['task_id'])")
LEASE=$(echo "$BRIEF" | "$PY" -c "import json,sys; print(json.load(sys.stdin)['brief']['lease_id'])")
RULES=$(echo "$BRIEF" | "$PY" -c "import json,sys; print(len(json.load(sys.stdin)['brief']['owner_rules']))")
echo "stand-in executor received $RULES owner rule(s); nothing real was run" | \
  SSH_ORIGINAL_COMMAND="worker-report --task $TASK --lease $LEASE --status done --session sess-demo" \
  "$PY" -m relay.gate --principal worker --config "$D/config.json"
echo "## what Muse reads back"
as muse 'digest' | "$PY" -m json.tool --no-ensure-ascii
echo "## owner inbox and log check"
owner inbox | "$PY" -c "import json,sys; print([m['kind'] for m in json.load(sys.stdin)['messages']])"
owner verify-log | tr -d '\n '; echo
