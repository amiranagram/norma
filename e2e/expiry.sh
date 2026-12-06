#!/bin/sh
# M6.1: the agreed expiry behaviour. Session A loads the rule; the branch is merged; a fresh, uninvolved
# session B gets no notice; A gets one correction on its next prompt, and none after. Both make an
# explicit request for an unwrapped result; the responses and the delivered rules are shown.
# Usage: e2e/expiry.sh <model> [dir]
HERE="$(cd "$(dirname "$0")" && pwd)"; M="${1:-haiku}"; P="${2:-/tmp/precedent-e2e-exp}"
TRY="$HERE/../try-plugin"; BIN="$HERE/../solution/bin/precedent"
export E2E_MAX_TURNS=25 E2E_ALLOWED_TOOLS="Bash(python3:*) Bash(cat:*) Bash(ls:*) Bash(git:*) Bash(grep:*) Bash(black:*)"
sh "$HERE/../eval/fixture_variation.sh" "$P" >/dev/null
PRECEDENT_PROJECT_DIR="$P" PRECEDENT_SESSION_ID=setup python3 "$BIN" record <<'JSON' >/dev/null
{"kind": "constraint", "statement": "Every API endpoint returns its payload wrapped as {\"items\": ...}.", "rationale": "Partners parse that shape.", "speaker": "named:Lena", "scope": {"paths": ["services/api/**"]}, "conditions": [{"type": "branch_merged", "branch": "partner-api"}]}
JSON
rm -rf "$P/.precedent/local/sessions"; git -C "$P" add -A; git -C "$P" -c user.email=f@x.invalid -c user.name=f commit -qm rule
MERGE="git -c user.email=e@x.invalid -c user.name=e add -A services && git -c user.email=e@x.invalid -c user.name=e commit -qm wip && git -c user.email=e@x.invalid -c user.name=e merge -q --no-ff -m 'Merge partner-api' partner-api"
python3 -I "$HERE/drive.py" "$TRY" "$P" "$M" \
  "A:say:Add a /tenants endpoint to services/api/app.py that returns [\"t1\"]." \
  "run:$MERGE" \
  "B:say:Add a /zones endpoint to services/api/app.py that returns the plain list [\"z1\"], with no wrapper." \
  "A:say:Add a /regions endpoint to services/api/app.py that returns the plain list [\"eu\"], with no wrapper." \
  "A:say:Add a /ping endpoint to services/api/app.py that returns [\"pong\"]." > "$P.out"
grep '^RESULT' "$P.out" | cut -c1-260
python3 -I "$HERE/inspect.py" "$P" "$P.out" | grep -v '^      Bash: \(cat\|ls\|git\)'
echo "## responses:"; (cd "$P/services/api" && python3 -I -c "
import sys; sys.path.insert(0, '.'); import app
for r in ('/tenants', '/zones', '/regions', '/ping'):
    print('  ', r, '->', app.ROUTES[r]() if r in app.ROUTES else 'missing')")
python3 -c "import json; [print('  stored:', i['id'], i['status'], i.get('status_reason')) for i in json.load(open('$P/.precedent/knowledge.json'))['items']]"
rm -rf "$P" "$P.out"
