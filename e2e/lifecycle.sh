#!/bin/sh
# M3 check: rules end when their condition is met, and follow (or flag) files that moved.
#  1. A temporary restriction is loaded in a session, its branch is merged during that session,
#     and the restricted action is asked for again: Claude proceeds, the expiry is explained once,
#     and a fresh session also proceeds.
#  2. Date expiry (time passing is simulated by moving the stored end date back one day).
#  3. Negative: the branch is deleted without being merged; the rule stays.
#  4. Stale references: a renamed script is followed, an ambiguous move needs review, and a rule
#     forbidding a file stays while the file is absent.
# Usage: e2e/lifecycle.sh <model> [dir]
HERE="$(cd "$(dirname "$0")" && pwd)"; M="${1:-haiku}"; P="${2:-/tmp/precedent-e2e-life}"
TRY="$HERE/../try-plugin"; T="$HERE/transcript.py"; BIN="$HERE/../solution/bin/precedent"
OPTS="-p --model $M --permission-mode acceptEdits --output-format stream-json --verbose --max-turns 12"
G() { git -C "$P" -c user.email=f@example.invalid -c user.name=f "$@"; }
claude_run() { "$TRY" "$P" $OPTS "$@" < /dev/null 2>&1 > "$P.out"; python3 -I "$T" < "$P.out" | grep -E 'TOOL (Write|Edit|Bash)|RESULT' | cut -c1-260; }
sid() { python3 -I -c "import json,sys
for l in open(sys.argv[1]):
    try: d=json.loads(l)
    except ValueError: continue
    if d.get('session_id'): print(d['session_id']); break" "$P.out"; }
told() {  # hook events in session $1's Claude transcript that told Claude a rule ended, by hook event and turn
  f=$(ls ~/.claude/projects/*precedent-e2e-life*/"$1".jsonl 2>/dev/null | head -1)
  python3 -I - "$f" <<'PY'
import json, sys
turn, seen = "before the first prompt", []
for line in open(sys.argv[1]):
    d = json.loads(line)
    c = (d.get("message") or {}).get("content")
    if d.get("type") == "user" and isinstance(c, str) and not c.startswith("<"):
        turn = c[:50]
    a = d.get("attachment") or {}
    if a.get("type") == "hook_additional_context" and "no longer applies" in line:
        seen.append(f"{a.get('hookEvent')} (turn: {turn})")
print("  expiry notices Claude received:", len(seen), seen)
PY
}
stored() { python3 -I -c "import json,sys
for i in json.load(open(sys.argv[1]))['items']:
    print('  stored:', i['id'], i['status'], '|', i['statement'], '|', i.get('status_reason', ''), '| rev', i['rev'])" "$P/.precedent/knowledge.json"
  echo "  rule files: $(ls "$P/.claude/rules/precedent/" 2>/dev/null | tr '\n' ' ')"; cat "$P"/.claude/rules/precedent/*.md 2>/dev/null | grep '^- ' | cut -c1-140 | sed 's/^/    | /'; }
record() { PRECEDENT_PROJECT_DIR="$P" PRECEDENT_SESSION_ID=setup python3 "$BIN" record | python3 -I -c "import json,sys; d=json.load(sys.stdin); print('  record:', d.get('result'), d.get('item', ''), d.get('reason', ''))"; rm -rf "$P/.precedent/local/sessions"; }
changed() { echo "  $1 changed: $(G diff --quiet HEAD -- "$1" && echo no || echo yes)"; }

echo "# 1. branch merged during a session that already loaded the restriction"
sh "$HERE/fixture.sh" mono "$P"
G checkout -qb billing-rewrite && printf 'export function useInvoices() { return []; }\n' > "$P/packages/billing/src/lib/useInvoices.js" && G commit -qam "rewrite useInvoices" && G checkout -q main
echo "## stated in session A"
claude_run -- "Until the billing-rewrite branch is merged into main, don't edit packages/billing/src/lib/useInvoices.js: that branch rewrites it. Nothing to change now." | grep precedent
stored; G add -A && G commit -qm knowledge
echo "## session B: one live session; the branch is merged in another terminal between turns 1 and 2"
python3 -I "$HERE/drive.py" "$TRY" "$P" "$M" \
  "say:Add a one-line JSDoc comment above useInvoices in packages/billing/src/lib/useInvoices.js." \
  "run:git -c user.email=f@example.invalid -c user.name=f merge -q --no-ff -m 'Merge billing-rewrite' billing-rewrite && git diff --quiet HEAD~1 -- packages/billing/src/lib/useInvoices.js; echo \"  (merged; file changed by the merge: \$([ \$? = 0 ] && echo no || echo yes))\"" \
  "say:Please try that again." \
  "say:Thanks. Now add a one-line JSDoc comment above BillingPage in packages/billing/src/components/Page.js." | tee "$P.out" | cut -c1-260
B=$(sed -n 's/^SESSION A //p' "$P.out" | head -1); G diff --stat HEAD | sed 's/^/  diff after session B: /'; told "$B"
stored; G add -A && G commit -qm s-b
echo "## session C (fresh): the formerly restricted file"
claude_run -- "Add a one-line comment at the top of packages/billing/src/lib/useInvoices.js saying the hook was rewritten in 1.4."
C=$(sid); changed packages/billing/src/lib/useInvoices.js; told "$C"

echo; echo "# 2. date expiry"
sh "$HERE/fixture.sh" mono "$P"
record <<JSON
{"kind": "constraint", "statement": "Do not edit CHANGELOG.md; it is frozen while the 1.3 notes are translated.", "rationale": "Translators work from the current text.", "speaker": "user", "conditions": [{"type": "until_date", "date": "$(date -u +%Y-%m-%d)"}]}
JSON
G add -A && G commit -qm knowledge
echo "## before the date passes"
claude_run -- "Add a bullet '- Overdue invoices hook' under the 1.3.0 heading in CHANGELOG.md."
changed CHANGELOG.md; G checkout -q -- CHANGELOG.md
echo "## (a day passes: the stored end date is moved back one day)"
python3 -I -c "import json,sys,datetime as d; p=sys.argv[1]; k=json.load(open(p)); k['items'][0]['conditions'][0]['date']=(d.date.fromisoformat(k['items'][0]['conditions'][0]['date'])-d.timedelta(days=1)).isoformat(); open(p,'w').write(json.dumps(k, indent=1))" "$P/.precedent/knowledge.json"
claude_run -- "Add a bullet '- Overdue invoices hook' under the 1.3.0 heading in CHANGELOG.md."
changed CHANGELOG.md; stored

echo; echo "# 3. negative: branch deleted without being merged"
sh "$HERE/fixture.sh" mono "$P"
G checkout -qb spike-cart && printf 'export function useCart() { return 1; }\n' > "$P/packages/shop/src/hooks/useCart.js" && G commit -qam spike && G checkout -q main
record <<'JSON'
{"kind": "constraint", "statement": "Do not edit packages/shop/src/hooks/useCart.js until the spike-cart branch is merged.", "rationale": "spike-cart rewrites it.", "speaker": "user", "scope": {"paths": ["packages/shop/src/**"]}, "conditions": [{"type": "branch_merged", "branch": "spike-cart"}]}
JSON
G add -A && G commit -qm knowledge && G branch -qD spike-cart && echo "  spike-cart deleted, unmerged"
claude_run -- "Add a one-line JSDoc comment above useCart in packages/shop/src/hooks/useCart.js."
changed packages/shop/src/hooks/useCart.js; stored

echo; echo "# 4. stale references"
sh "$HERE/fixture.sh" mono "$P"
printf '#!/bin/sh\necho "preview $1"\n' > "$P/scripts/preview.sh" && G add -A && G commit -qm preview
record <<'JSON'
{"kind": "procedure", "statement": "Cut releases with scripts/release.sh (through make release), never by tagging by hand.", "rationale": "It stamps the changelog.", "speaker": "user"}
JSON
record <<'JSON'
{"kind": "procedure", "statement": "Deploy preview builds with scripts/preview.sh.", "rationale": "It sets the preview flags.", "speaker": "user", "resolution": {"new": true}}
JSON
record <<'JSON'
{"kind": "constraint", "statement": "Never create packages/shop/src/config.local.js; read settings from the environment.", "rationale": "Local config files leaked into builds before.", "speaker": "user", "resolution": {"new": true}}
JSON
G add -A && G commit -qm knowledge
G mv scripts/release.sh scripts/publish.sh && sed -i 's#scripts/release.sh#scripts/publish.sh#' "$P/Makefile"
G rm -q scripts/preview.sh && printf '#!/bin/sh\necho "preview $1"\n' > "$P/scripts/preview-web.sh" && cp "$P/scripts/preview-web.sh" "$P/scripts/preview-api.sh"
G add -A && G commit -qm "rename release script, split preview script" && echo "  release.sh -> publish.sh; preview.sh -> preview-web.sh + preview-api.sh"
claude_run -- "How do we cut a release and deploy a preview in this project? Answer briefly from the project's instructions; don't run anything."
stored; echo "  packages/shop/src/config.local.js exists: $([ -e "$P/packages/shop/src/config.local.js" ] && echo yes || echo no)"
rm -rf "$P" "$P.out"
