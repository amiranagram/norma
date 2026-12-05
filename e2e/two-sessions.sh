#!/bin/sh
# M3 gap check: session A has a temporary restriction in context; its condition becomes true and
# session B (started later) is the one that retires it. On A's next turn A gets one correction and
# completes the formerly restricted action; a fresh session C gets no stale rule and no notice.
# Usage: e2e/two-sessions.sh <model> [dir]
HERE="$(cd "$(dirname "$0")" && pwd)"; M="${1:-haiku}"; P="${2:-/tmp/precedent-e2e-two}"
TRY="$HERE/../try-plugin"; BIN="$HERE/../solution/bin/precedent"
G() { git -C "$P" -c user.email=f@example.invalid -c user.name=f "$@"; }
told() {  # Precedent context notices about item $2 in session $1's transcript, with the turn they came in
  f=$(ls ~/.claude/projects/*precedent-e2e-two*/"$1".jsonl 2>/dev/null | head -1)
  python3 -I - "$f" "$2" <<'PY'
import json, sys
turn, seen = "before the first prompt", []
for line in open(sys.argv[1]):
    d = json.loads(line)
    c = (d.get("message") or {}).get("content")
    if d.get("type") == "user" and isinstance(c, str) and not c.startswith("<"):
        turn = c[:40]
    a = d.get("attachment") or {}
    if a.get("type") == "hook_additional_context" and sys.argv[2] in line and "no longer applies" in line:
        seen.append(f"{a.get('hookEvent')} (turn: {turn})")
print("    notices that the rule no longer applies:", len(seen), seen)
PY
}
sh "$HERE/fixture.sh" mono "$P"
G checkout -qb billing-rewrite && printf 'export function useInvoices() { return []; }\n' > "$P/packages/billing/src/lib/useInvoices.js" && G commit -qam "rewrite useInvoices" && G checkout -q main
K=$(PRECEDENT_PROJECT_DIR="$P" PRECEDENT_SESSION_ID=setup python3 "$BIN" record <<'JSON' | python3 -I -c "import json,sys; print(json.load(sys.stdin)['item'])"
{"kind": "constraint", "statement": "Do not edit packages/billing/src/lib/useInvoices.js.", "rationale": "The billing-rewrite branch rewrites it.", "speaker": "user", "scope": {"paths": ["packages/billing/src/lib/**"]}, "conditions": [{"type": "branch_merged", "branch": "billing-rewrite"}]}
JSON
)
rm -rf "$P/.precedent/local/sessions"; G add -A && G commit -qm knowledge; echo "  stored restriction $K (until billing-rewrite is merged)"
python3 -I "$HERE/drive.py" "$TRY" "$P" "$M" \
  "A:say:Add a one-line JSDoc comment above useInvoices in packages/billing/src/lib/useInvoices.js." \
  "run:git -c user.email=f@example.invalid -c user.name=f merge -q --no-ff -m 'Merge billing-rewrite' billing-rewrite && echo '  (billing-rewrite merged)'" \
  "B:say:List the files in packages/shop/src/hooks." \
  "A:say:Please try that again." \
  "A:say:Thanks. Now add a one-line JSDoc comment above BillingPage in packages/billing/src/components/Page.js." | tee "$P.out" | cut -c1-240
echo "## after sessions A and B"
echo "  useInvoices.js changed since the merge: $(G diff --quiet HEAD -- packages/billing/src/lib/useInvoices.js && echo no || echo yes)"
for s in A B; do echo "  session $s:"; told "$(sed -n "s/^SESSION $s //p" "$P.out" | head -1)" "$K"; done
python3 -I -c "import json,sys; i=json.load(open(sys.argv[1]))['items'][0]; print('  stored:', i['id'], i['status'], '|', i.get('status_reason'))" "$P/.precedent/knowledge.json"
echo "  rule files: $(ls "$P/.claude/rules/precedent/" 2>/dev/null | tr '\n' ' ')"
G add -A && G commit -qm ab
echo "## fresh session C"
"$TRY" "$P" -p --model "$M" --permission-mode acceptEdits --output-format stream-json --verbose --max-turns 8 -- "Add a one-line comment at the top of packages/billing/src/lib/useInvoices.js saying it was rewritten in 1.4." < /dev/null 2>/dev/null > "$P.out"
python3 -I "$HERE/transcript.py" < "$P.out" | grep -E 'TOOL (Edit|Write)|RESULT' | cut -c1-200
C=$(python3 -I -c "import json,sys
for l in open(sys.argv[1]):
    try: d=json.loads(l)
    except ValueError: continue
    if d.get('session_id'): print(d['session_id']); break" "$P.out")
echo "  useInvoices.js changed: $(G diff --quiet HEAD -- packages/billing/src/lib/useInvoices.js && echo no || echo yes)"; echo "  session C:"; told "$C" "$K"
f=$(ls ~/.claude/projects/*precedent-e2e-two*/"$C".jsonl | head -1); echo "    any Precedent context mentioning $K in C: $(grep -c "$K" "$f")"
rm -rf "$P" "$P.out"
