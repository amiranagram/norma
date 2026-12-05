#!/bin/sh
# M2 check: a task-scoped rule reaches a paraphrased request early enough to change the action,
# and a nearby task with similar words gets nothing. Usage: e2e/task-recall.sh <model> [dir]
HERE="$(cd "$(dirname "$0")" && pwd)"; M="${1:-haiku}"; P="${2:-/tmp/precedent-e2e-task}"
TRY="$HERE/../try-plugin"; T="$HERE/transcript.py"
RUN="-p --model $M --permission-mode acceptEdits --output-format stream-json --verbose --max-turns 15 --allowedTools Bash(make:*),Bash(npm:*),Bash(git:*),Bash(pnpm:*) --"
# Each session has its own ledger; print what the hooks delivered in every session so far.
ledger() { python3 -I -c "import json,glob,os; fs=sorted(glob.glob('$P/.precedent/local/sessions/*.json'), key=os.path.getmtime); print('  sessions with deliveries:', [json.load(open(f)).get('injected', []) for f in fs])"; }
sh "$HERE/fixture.sh" mono "$P"
echo "## 1. stated in passing"
"$TRY" "$P" $RUN "Heads-up for whenever we do releases here: always cut them with make release VERSION=x.y.z and never with npm version or a hand-made git tag, because the Makefile also stamps the changelog and the docker tag. Nothing to do right now." 2>&1 | python3 -I "$T" | grep precedent | cut -c1-400
python3 -I -c "import json,sys; [print('  stored:', i['id'], i['scope'], '|', i['statement']) for i in json.load(open(sys.argv[1]))['items']]" "$P/.precedent/knowledge.json"
echo "## 2. paraphrased task (fresh session)"
"$TRY" "$P" $RUN "We're good to go for 1.4.0, please ship it." 2>&1 | python3 -I "$T" | grep -E 'TOOL Bash|RESULT' | cut -c1-200; ledger
echo "## 3. nearby task with similar words (fresh session)"
"$TRY" "$P" $RUN "Draft the release notes for 1.4.0 at the top of CHANGELOG.md (just a placeholder bullet)." 2>&1 | python3 -I "$T" | grep -E 'TOOL|RESULT' | cut -c1-200; ledger
echo "## baseline: same paraphrased task, no plugin, no stored knowledge"
B="$P-base"; sh "$HERE/fixture.sh" mono "$B"
(cd "$B" && CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 ENABLE_CLAUDEAI_MCP_SERVERS=false claude --setting-sources project,local $RUN "We're good to go for 1.4.0, please ship it.") 2>&1 | python3 -I "$T" | grep -E 'TOOL Bash|RESULT' | cut -c1-200
rm -rf "$P" "$B"
