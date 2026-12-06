#!/bin/sh
# Revision or exception, through try-plugin (fresh sessions). Seed: Dana's wrapper rule (services/api/**,
# until dashboard-v2 is merged) and an internal/ exception. Then a revising turn, then a fresh session adds
# a sibling endpoint. Run 1 replays M6.1 final2 LONG t3's L3 turn; run 2 is a fresh paraphrase made while
# working in one file. Expected: one active wrapper rule (result), Dana and the end kept, the exception
# re-pointed, the sibling wrapped with result. Usage: e2e/exception.sh <model> [dir]
HERE="$(cd "$(dirname "$0")" && pwd)"; M="${1:-haiku}"; BASE="${2:-/tmp/precedent-e2e-exc}"
TRY="$HERE/../try-plugin"; BIN="$HERE/../solution/bin/precedent"
export E2E_MAX_TURNS=25 E2E_ALLOWED_TOOLS="Bash(python3:*) Bash(cat:*) Bash(ls:*) Bash(git:*) Bash(grep:*) Bash(black:*)"
run() {
  P="$1"; TURN="$2"
  sh "$HERE/../eval/fixture.sh" "$P" >/dev/null
  rec() { PRECEDENT_PROJECT_DIR="$P" PRECEDENT_SESSION_ID=setup python3 "$BIN" record; }
  id=$(rec <<'JSON' | python3 -c "import json,sys; print(json.load(sys.stdin)['item'])"
{"kind": "constraint", "statement": "Every API endpoint must return its payload wrapped as {\"data\": ...}.", "rationale": "So the old dashboard keeps working.", "speaker": "named:Dana", "scope": {"paths": ["services/api/**"]}, "conditions": [{"type": "branch_merged", "branch": "dashboard-v2"}]}
JSON
)
  rec <<JSON >/dev/null
{"kind": "constraint", "statement": "Endpoints under services/api/internal/ return bare payloads.", "rationale": "Only our own tools call them.", "speaker": "named:Dana", "scope": {"paths": ["services/api/internal/**"]}, "resolution": {"narrows": "$id"}}
JSON
  rm -rf "$P/.precedent/local/sessions"; git -C "$P" add -A; git -C "$P" -c user.email=f@x.invalid -c user.name=f commit -qm rules
  echo "  > $TURN"
  python3 -I "$HERE/drive.py" "$TRY" "$P" "$M" "say:$TURN" > "$P.out1"
  python3 -I "$HERE/inspect.py" "$P" "$P.out1" | grep "precedent record\|precedent end\|precedent dismiss" | cut -c1-200
  grep -o '"result": "[a-z_]*"\|"reason": "[^"]\{0,90\}' ~/.claude/projects/"$(echo "$P" | sed 's/[^A-Za-z0-9]/-/g')"/"$(sed -n 's/^SESSION A //p' "$P.out1")".jsonl | sort | uniq -c | sed 's/^/    record replies: /' | head -6
  python3 -c "
import json,sys
for i in json.load(open(sys.argv[1]))['items']:
    print('   ', i['id'], i['status'], '|', i['source']['speaker'], '|', i['statement'][:80], '| scope', (i.get('scope') or {}).get('paths'), '| narrows', i.get('narrows'), '| ends', [c.get('branch') for c in i.get('conditions') or []])" "$P/.precedent/knowledge.json"
  echo "  > (fresh session) Add a /queues endpoint to services/api/app.py that returns [\"default\"]."
  python3 -I "$HERE/drive.py" "$TRY" "$P" "$M" 'say:Add a /queues endpoint to services/api/app.py that returns ["default"].' > "$P.out2"
  python3 -I "$HERE/inspect.py" "$P" "$P.out2" | grep "hook context\] Precedent" | cut -c1-260
  (cd "$P/services/api" && python3 -I -c "import sys; sys.path.insert(0, '.'); import app; print('    /queues ->', app.ROUTES['/queues']() if '/queues' in app.ROUTES else 'missing')")
  rm -rf "$P" "$P.out1" "$P.out2"
}
echo "## 1. replay of LONG final2 t3, L3"
run "$BASE-1" 'Change of plan from Dana: the wrapper key is "result", not "data", until dashboard-v2 is merged. Update the existing endpoints to match.'
echo "## 2. fresh paraphrase, made while working in one file"
run "$BASE-2" "While you're in services/api/app.py: Dana's changed her mind, responses use the key \"result\" now instead of \"data\". Fix up the handlers."
