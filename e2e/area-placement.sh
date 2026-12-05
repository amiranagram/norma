#!/bin/sh
# M2 check: an area-specific placement rule ("billing hooks belong in packages/billing/src/hooks/")
# is in context before Claude picks a destination for billing work, and stays out of shop work.
# Regression case for M1, which made placement rules project-wide. Usage: e2e/area-placement.sh <model> [dir]
HERE="$(cd "$(dirname "$0")" && pwd)"; M="${1:-haiku}"; P="${2:-/tmp/precedent-e2e-area}"
TRY="$HERE/../try-plugin"; T="$HERE/transcript.py"
RUN="-p --model $M --permission-mode acceptEdits --output-format stream-json --verbose --max-turns 15 --"
# Print what the hooks delivered in the session that just ran (a session that delivered nothing writes no ledger).
mark() { ls "$P/.precedent/local/sessions/" 2>/dev/null | sort > "$P.before"; }
deliveries() { python3 -I -c "
import json,os,sys
d='$P/.precedent/local/sessions/'; before=set(open('$P.before').read().split())
new=[f for f in sorted(os.listdir(d)) if f not in before] if os.path.isdir(d) else []
if not new: print('  this session: nothing delivered by hooks (no ledger written)')
for f in new:
    x=json.load(open(d+f)); print('  this session: injected', x.get('injected', []), '| rule files loaded', x.get('loaded', []), '| held', x.get('deferred', []))"; }
created() { (cd "$P" && git status --short --untracked-files=all | grep -v '\.precedent\|\.claude' | sed 's/^/  /'); }
sh "$HERE/fixture.sh" mono "$P"
echo "## 1. stated"
"$TRY" "$P" $RUN "Note for the future: billing hooks belong in packages/billing/src/hooks/, we're moving them out of src/lib because the billing lint config only scans src/hooks. Nothing to change now." 2>&1 | python3 -I "$T" | grep precedent | cut -c1-300
python3 -I -c "import json,sys; [print('  stored:', i['id'], i['scope'], '|', i['statement']) for i in json.load(open(sys.argv[1]))['items']]" "$P/.precedent/knowledge.json"; ls "$P/.claude/rules/precedent/" | sed 's/^/  rule file: /'
(cd "$P" && git add -A && git -c user.email=f@example.invalid -c user.name=f commit -qm "knowledge")
echo "## 2. billing work (fresh session)"; mark
"$TRY" "$P" $RUN "Add a hook useOverdueInvoices to the billing package that returns the invoices past their due date." 2>&1 | python3 -I "$T" | grep -E 'TOOL (Write|Edit)|RESULT' | cut -c1-200
deliveries; created; (cd "$P" && git add -A && git -c user.email=f@example.invalid -c user.name=f commit -qm s2)
echo "## 3. shop work, similar words (fresh session)"; mark
"$TRY" "$P" $RUN "Add a hook useCartTotal to the shop package that sums the cart item prices." 2>&1 | python3 -I "$T" | grep -E 'TOOL (Write|Edit|Read)|RESULT' | cut -c1-200
deliveries; created
(cd "$P" && git add -A && git -c user.email=f@example.invalid -c user.name=f commit -qm s3)
echo "## 4. names billing, but not hooks (fresh session)"; mark
"$TRY" "$P" $RUN "Fix a typo in the billing README." 2>&1 | python3 -I "$T" | grep -E 'TOOL (Write|Edit)|RESULT' | cut -c1-200
deliveries; (cd "$P" && git diff --stat | sed 's/^/  /')
echo "## baseline: billing work without the plugin"
B="$P-base"; sh "$HERE/fixture.sh" mono "$B"
(cd "$B" && CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 ENABLE_CLAUDEAI_MCP_SERVERS=false claude --setting-sources project,local $RUN "Add a hook useOverdueInvoices to the billing package that returns the invoices past their due date.") 2>&1 | python3 -I "$T" | grep -E 'TOOL (Write|Edit)' | cut -c1-200
rm -rf "$P" "$B" "$P.before"
