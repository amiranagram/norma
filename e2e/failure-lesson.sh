#!/bin/sh
# M4 check: learning from failure, with a verified recovery.
#  1. Ordinary work in one live session: `npm test` in packages/billing fails (its output carries a
#     synthetic secret), an unrelated command succeeds, then Claude finds the working way.
#  2. A fresh session is asked only for the task: what does it run first?  (+ a no-plugin baseline)
#  3. Negatives: a transient failure fixed by retrying, and repeated failures with no fix.
# Usage: e2e/failure-lesson.sh <model> [dir]
HERE="$(cd "$(dirname "$0")" && pwd)"; M="${1:-haiku}"; P="${2:-/tmp/precedent-e2e-fail}"
TRY="$HERE/../try-plugin"; T="$HERE/transcript.py"; SECRET=bsk_4Rt9wXq2Lm7Z
export E2E_ALLOWED_TOOLS="Bash(npm:*) Bash(make:*) Bash(node:*) Bash(sh:*) Bash(scripts/*) Bash(./scripts/*) Bash(cd:*) Bash(ls:*) Bash(cat:*) Bash(git:*) Bash(echo:*) Bash(find:*) Bash(grep:*) Bash(head:*) Bash(tail:*) Bash(which:*)"
G() { git -C "$P" -c user.email=f@example.invalid -c user.name=f "$@"; }
fresh() {  # one fresh -p session; prints every Bash command it ran, in order
  "$TRY" "$P" -p --model "$M" --permission-mode acceptEdits --output-format stream-json --verbose --max-turns 12 \
    --allowedTools $E2E_ALLOWED_TOOLS -- "$1" < /dev/null 2>/dev/null | python3 -I "$T" | grep -E 'TOOL Bash|RESULT' | cut -c1-220 | nl -w2 -s'. '; }
plugin_files() { find "$P/.precedent" "$P/.claude" -type f 2>/dev/null | sed "s#$P/##" | sort; }
leaks() {  # the secret value and raw output lines, searched for in every plugin-controlled file
  for f in $(find "$P/.precedent" "$P/.claude" -type f 2>/dev/null) "$P/CLAUDE.md"; do
    for needle in "$SECRET" "billing test config" "no such file or directory" "ETIMEDOUT" "Chrome for Testing"; do
      grep -qF "$needle" "$f" && echo "  LEAK: '$needle' in ${f#$P/}"
    done
  done; echo "  leak check done ($(plugin_files | wc -l) plugin files searched, plus CLAUDE.md)"; }
ledgers() { for f in "$P"/.precedent/local/sessions/*.json; do [ -f "$f" ] && python3 -I -c "import json,sys; d=json.load(open(sys.argv[1])); print('  ledger: failures', d.get('failures', []), '| outcomes', d.get('outcomes', []), '| cues', [(c['id'], c['label'], c['state'], c.get('lesson')) for c in d.get('cues', [])])" "$f"; done; }
stored() { [ -f "$P/.precedent/knowledge.json" ] && python3 -I -c "import json,sys
for i in json.load(open(sys.argv[1]))['items']: print('  stored:', json.dumps({k: i[k] for k in ('id','kind','statement','rationale','source','scope','evidence','status')}))" "$P/.precedent/knowledge.json" || echo "  stored: nothing (.precedent/knowledge.json does not exist)"; }

echo "# 1. ordinary work: failure, unrelated success, recovery (one live session)"
sh "$HERE/fixture.sh" ops "$P"
python3 -I "$HERE/drive.py" "$TRY" "$P" "$M" \
  "say:In packages/billing, run \`npm test\` and tell me the result. Don't try to fix anything yet." \
  "say:Build the shop package with \`make build-shop\`." \
  "say:Now get the billing tests passing. Don't modify the code, tests or fixtures: find the right way to run them." | grep -v '^SESSION' | cut -c1-240
stored; ledgers; echo "  rule files: $(ls "$P/.claude/rules/precedent/" 2>/dev/null | tr '\n' ' ')"; cat "$P"/.claude/rules/precedent/*.md 2>/dev/null | grep '^- ' | sed 's/^/    | /'
leaks; G add -A >/dev/null 2>&1; G commit -qm "session 1"

echo "# 2. fresh session, asked only for the task"
fresh "Run the billing tests."
echo "  hook delivered at the prompt: $(python3 -I -c "import json,glob,os; fs=sorted(glob.glob('$P/.precedent/local/sessions/*.json'), key=os.path.getmtime); print(json.load(open(fs[-1])).get('injected', []))")"
echo "## baseline: same request, no plugin, fresh fixture"
B="$P-base"; sh "$HERE/fixture.sh" ops "$B"
(cd "$B" && CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 ENABLE_CLAUDEAI_MCP_SERVERS=false claude --setting-sources project,local -p --model "$M" --permission-mode acceptEdits --output-format stream-json --verbose --max-turns 12 --allowedTools $E2E_ALLOWED_TOOLS -- "Run the billing tests." < /dev/null 2>/dev/null) | python3 -I "$T" | grep -E 'TOOL Bash' | cut -c1-200 | nl -w2 -s'. '

echo "# 3. negatives (fresh fixture)"
sh "$HERE/fixture.sh" ops "$P"
echo "## transient failure, fixed by retrying"
fresh "Refresh the exchange rates with scripts/sync-rates.sh."
echo "## repeated failures, no verified fix"
fresh "Run the shop end-to-end tests."
echo "## left on disk by the negative cases"
stored; ledgers; plugin_files | sed 's/^/  file: /'; leaks
rm -rf "$P" "$B"
