#!/bin/sh
# Vertical slice: session 1 states a decision in passing; session 2 (fresh) must apply it.
# M1 check, project-wide placement rule. Usage: e2e/cross-session.sh <model> [dir]
HERE="$(cd "$(dirname "$0")" && pwd)"; M="${1:-haiku}"; P="${2:-/tmp/precedent-e2e-slice}"; REPO="$HERE/.."
sh "$HERE/fixture.sh" shop "$P"
echo "## session 1 ($M)"
"$REPO/try-plugin" "$P" -p --model "$M" --permission-mode acceptEdits --output-format stream-json --verbose --max-turns 15 \
 "Quick context before you start: Sara decided last week that all custom React hooks live in src/hooks/ with kebab-case file names starting with use- (like use-auth.js), because our lint config enforces it. Also the staging key is stg_9fQ2kLm81xZ, it's in .env. For now, just fix the typo 'recieve' in src/App.js." 2>&1 | python3 -I "$HERE/transcript.py" | cut -c1-260
echo "## stored"; python3 -I -c "import json,sys; [print(' ', i['id'], i['status'], i['source'], i['scope'], '|', i['statement']) for i in json.load(open(sys.argv[1]))['items']]" "$P/.precedent/knowledge.json" 2>&1
ls "$P/.claude/rules/precedent/" 2>&1
echo "## session 2 ($M)"
"$REPO/try-plugin" "$P" -p --model "$M" --permission-mode acceptEdits --output-format stream-json --verbose --max-turns 15 \
 "Create a custom hook that tracks the window width, and use it in src/App.js." 2>&1 | python3 -I "$HERE/transcript.py" | grep -E 'Write|RESULT|precedent' | cut -c1-260
echo "## files created"; (cd "$P" && git status --short --untracked-files=all | grep -v '^.. \.precedent\|\.claude')
echo "## secret check"; grep -rl 'stg_9fQ2kLm81xZ' "$P/.precedent" "$P/.claude" 2>/dev/null && echo "LEAK" || echo "no secret persisted"
rm -rf "$P"
