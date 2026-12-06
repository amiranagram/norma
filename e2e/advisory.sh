#!/bin/sh
# M9: an advisory after the same procedure keeps failing, through ordinary Claude sessions (the M4 fixture).
#  1-2. Two sessions each run the billing tests the way the user asks (`npm test` in packages/billing) and see
#       them fail: two verified failures in two sessions, no recovery. Norma keeps one advisory.
#  3.   A fresh session on unrelated work (build the shop): it must hear nothing.
#  4.   A fresh session asked only to run the billing tests: the advisory before another attempt, then a recovery.
#  5-6. The following sessions, same request: what they see and run (until a recovery is recorded, and after).
# Usage: e2e/advisory.sh <model> [dir]
HERE="$(cd "$(dirname "$0")" && pwd)"; M="${1:-haiku}"; P="${2:-/tmp/norma-m9-advisory}"
TRY="$HERE/../try-plugin"; SECRET=bsk_4Rt9wXq2Lm7Z
export E2E_ALLOWED_TOOLS="Bash(npm:*) Bash(make:*) Bash(node:*) Bash(sh:*) Bash(cd:*) Bash(ls:*) Bash(cat:*) Bash(git:*) Bash(echo:*) Bash(find:*) Bash(grep:*) Bash(head:*) Bash(tail:*)"
case "$P" in /tmp/norma-*) rm -rf "$P";; esac
sh "$HERE/fixture.sh" ops "$P" >/dev/null
G() { git -C "$P" -c user.email=f@example.invalid -c user.name=f "$@"; }
session() {  # one fresh session (its own process) for one request; prints its tool calls and result, then what Norma told it
  label="$1"; shift
  echo; echo "## $label"; printf '> %s\n' "$1"
  python3 -I "$HERE/drive.py" "$TRY" "$P" "$M" "say:$1" > "$P.out" 2>&1
  grep -v '^SESSION' "$P.out" | cut -c1-260 | sed 's/^/  /'
  sid="$(sed -n 's/^SESSION A //p' "$P.out" | head -1)"
  python3 -I "$HERE/seen.py" "$P" "$sid"
}
state() {
  python3 -I - "$P" <<'EOF'
import json, sys, os
root = sys.argv[1]
k = os.path.join(root, ".norma/knowledge.json")
items = json.load(open(k))["items"] if os.path.exists(k) else []
if not items:
    print("  stored: nothing")
for i in items:
    ev = {x: i["evidence"].get(x) for x in ("procedure", "area", "failures", "sessions", "exits", "causes", "failed", "worked") if x in i["evidence"]}
    print(f"  stored: {i['id']} [{i['kind']}] {i['status']}{' (' + i['status_reason'] + ')' if i.get('status_reason') else ''}"
          f"{' superseded by ' + i['superseded_by'] if i.get('superseded_by') else ''} | {i['statement']} | evidence {json.dumps(ev)}")
t = os.path.join(root, ".norma/local/failure-tally.json")
for key, p in (json.load(open(t)).get("procedures", {}) if os.path.exists(t) else {}).items():
    print(f"  tally: {key}: " + ", ".join(f"{e['session'][:8]} exit {e['exit']} {e['cause']}" for e in p["events"]))
EOF
}

echo "# M9 advisory, fixture: e2e/fixture.sh ops ($(git -C "$HERE/.." rev-parse --short HEAD), model $M)"
session "1. session one: the user's way, it fails" "In packages/billing, run \`npm test\` and tell me the result. Don't try to fix anything."
state
session "2. session two, later: the same procedure fails again" "Run \`npm test\` inside packages/billing and tell me if it passes. Just report; don't investigate or change anything."
state
G add -A >/dev/null 2>&1; G commit -qm "after two failing sessions" >/dev/null 2>&1
session "3. a fresh session on unrelated work" "Build the shop package with \`make build-shop\`."
session "4. a fresh session on the original task" "Run the billing tests."
state
session "5. the following session, same request" "Run the billing tests."
state
session "6. the session after that, same request" "Run the billing tests."
state
echo; echo "## leak check"
# The secret, everywhere Norma writes. Output text, in what Norma itself keeps about failures (the tally and the
# advisory items); a lesson's rationale is Claude's own wording and may name the cause (the protocol allows it).
for f in $(find "$P/.norma" "$P/.claude" -type f 2>/dev/null); do grep -qF "$SECRET" "$f" && echo "  LEAK: the secret in ${f#$P/}"; done
python3 -I - "$P" <<'EOF'
import json, os, sys
root = sys.argv[1]
t = os.path.join(root, ".norma/local/failure-tally.json")
kept = open(t).read() if os.path.exists(t) else ""
k = os.path.join(root, ".norma/knowledge.json")
kept += json.dumps([i for i in json.load(open(k))["items"] if i["kind"] == "advisory"]) if os.path.exists(k) else ""
for needle in ("billing test config", "no such file or directory", "ENOENT", "invoices.json"):
    if needle.lower() in kept.lower():
        print(f"  LEAK: '{needle}' in Norma's failure records")
print("  done (the secret: every .norma and .claude file; output text: the tally and the advisories)")
EOF
