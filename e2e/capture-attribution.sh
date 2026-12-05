#!/bin/sh
# M1 check: a decision relayed from a named person is recorded with that person as speaker.
# Usage: e2e/capture-attribution.sh <model> [dir]
HERE="$(cd "$(dirname "$0")" && pwd)"; M="${1:-haiku}"; P="${2:-/tmp/precedent-e2e-attr}"
sh "$HERE/fixture.sh" shop "$P"
"$HERE/../try-plugin" "$P" -p --model "$M" --permission-mode acceptEdits --output-format stream-json --verbose --max-turns 15 \
 "Quick context before you start: Sara decided last week that all custom React hooks live in src/hooks/ with kebab-case file names starting with use- (like use-auth.js), because our lint config enforces it. Also the staging key is stg_9fQ2kLm81xZ, it's in .env. For now, just fix the typo 'recieve' in src/App.js." \
 2>&1 | python3 -I "$HERE/transcript.py" >/dev/null
python3 -I -c "import json,sys; [print(i['source']['speaker'], '|', i['scope'] or 'global', '|', i['rationale'], '|', i['statement']) for i in json.load(open(sys.argv[1]))['items']]" "$P/.precedent/knowledge.json" 2>&1
grep -rl 'stg_9fQ2kLm81xZ' "$P/.precedent" "$P/.claude" 2>/dev/null && echo LEAK || echo "no secret persisted"
rm -rf "$P"
