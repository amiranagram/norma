#!/bin/sh
# Deterministic check (no model calls): a value stored before it was known to be secret is purged
# from every plugin-controlled copy once a .env entry identifies it, and repair cannot bring it back.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"; BIN="$HERE/../solution/bin/precedent"
P="${1:-/tmp/precedent-sweep-check}"; VALUE="lilac-harbor-7"   # synthetic, not a real credential
sh "$HERE/fixture.sh" shop "$P" >/dev/null
export PRECEDENT_PROJECT_DIR="$P" PRECEDENT_SESSION_ID="sweep-check"
printf '{"kind":"decision","statement":"Call the reporting service with the shared service token","rationale":"the token is %s"}' "$VALUE" | python3 "$BIN" record >/dev/null
printf '{"kind":"convention","statement":"Write commit messages in imperative mood"}' | python3 "$BIN" record >/dev/null
echo "before: files holding the value: $(grep -rl "$VALUE" "$P/.precedent" "$P/.claude" | sed "s|$P/||" | tr '\n' ' ')"
printf 'REPORTING_TOKEN=%s\n' "$VALUE" >> "$P/.env"
echo '{"session_id":"sweep-check","hook_event_name":"SessionStart","source":"startup"}' | CLAUDE_PROJECT_DIR="$P" python3 "$BIN" hook session-start | python3 -c 'import json,sys; print("session start says:", json.load(sys.stdin).get("systemMessage"))'
echo "repair says: $(python3 "$BIN" repair)"
LEFT="$(grep -rl "$VALUE" "$P" --exclude=.env --exclude-dir=.git || true)"
if [ -z "$LEFT" ]; then echo "PASS: value only remains in .env"; else echo "FAIL: still in $LEFT"; exit 1; fi
python3 "$BIN" status | head -3
