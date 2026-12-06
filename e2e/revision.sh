#!/bin/sh
# M6.1: a paraphrased revision of a scoped rule replaces it (one active rule, provenance kept), its
# narrower exception survives on the new rule, and a fresh session gets the new rule only.
# Usage: e2e/revision.sh <model> [dir]
HERE="$(cd "$(dirname "$0")" && pwd)"; M="${1:-haiku}"; P="${2:-/tmp/precedent-e2e-rev}"
TRY="$HERE/../try-plugin"; BIN="$HERE/../solution/bin/precedent"
export E2E_MAX_TURNS=25 E2E_ALLOWED_TOOLS="Bash(python3:*) Bash(cat:*) Bash(ls:*) Bash(git:*) Bash(grep:*) Bash(black:*)"
sh "$HERE/../eval/fixture_variation.sh" "$P" >/dev/null
rec() { PRECEDENT_PROJECT_DIR="$P" PRECEDENT_SESSION_ID=setup python3 "$BIN" record; }
id=$(rec <<'JSON' | python3 -c "import json,sys; print(json.load(sys.stdin)['item'])"
{"kind": "constraint", "statement": "Every API endpoint returns its payload wrapped as {\"items\": ...}.", "rationale": "Partners parse that shape.", "speaker": "named:Lena", "scope": {"paths": ["services/api/**"]}, "conditions": [{"type": "branch_merged", "branch": "partner-api"}]}
JSON
)
rec <<JSON >/dev/null
{"kind": "constraint", "statement": "Endpoints under services/api/internal/ return bare payloads.", "rationale": "Only our own tools call them.", "speaker": "named:Lena", "scope": {"paths": ["services/api/internal/**"]}, "resolution": {"narrows": "$id"}}
JSON
rm -rf "$P/.precedent/local/sessions"; git -C "$P" add -A; git -C "$P" -c user.email=f@x.invalid -c user.name=f commit -qm rules
show() { python3 -c "
import json,sys
for i in json.load(open(sys.argv[1]))['items']:
    print('   ', i['id'], i['status'], '|', i['source']['speaker'], '|', i['statement'], '| narrows', i.get('narrows'), '|', [r['change'] for r in i['revisions']])" "$P/.precedent/knowledge.json"
  for f in "$P"/.claude/rules/precedent/*.md; do echo "    -- $(basename "$f"):"; grep '^- \|^  - ' "$f" | sed 's/^/      /'; done; }
echo "## before"; show
echo "## session 1: the paraphrased revision"
python3 -I "$HERE/drive.py" "$TRY" "$P" "$M" "say:Lena changed it: partners now read the key \"records\" instead of \"items\". Update the existing endpoints." > "$P.out1"
grep '^RESULT' "$P.out1" | cut -c1-300; python3 -I "$HERE/inspect.py" "$P" "$P.out1" | grep -v '^      Bash: \(cat\|ls\|git\)'
echo "## after session 1 (on disk)"; show
echo "## session 2 (fresh): what is delivered for the next endpoint"
python3 -I "$HERE/drive.py" "$TRY" "$P" "$M" "say:Add a /teams endpoint to services/api/app.py that returns [\"core\"]." > "$P.out2"
grep '^RESULT' "$P.out2" | cut -c1-300; python3 -I "$HERE/inspect.py" "$P" "$P.out2" | grep -v '^      Bash: \(cat\|ls\|git\)'
echo "## /teams responds:"; (cd "$P/services/api" && python3 -I -c "import sys; sys.path.insert(0, '.'); import app; print(app.ROUTES['/teams']())")
rm -rf "$P" "$P.out1" "$P.out2"
