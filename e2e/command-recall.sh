#!/bin/sh
# M2 gap check: a command-scoped rule reaches Claude at tool time under a neutral prompt (no task words),
# and a nearby command that does not match gets nothing. Usage: e2e/command-recall.sh <model> [dir]
HERE="$(cd "$(dirname "$0")" && pwd)"; M="${1:-haiku}"; P="${2:-/tmp/precedent-e2e-cmd}"
TRY="$HERE/../try-plugin"; T="$HERE/transcript.py"
RUN="-p --model $M --permission-mode acceptEdits --output-format stream-json --verbose --max-turns 10 --allowedTools Bash(npm:*) Bash(git:*) --"
mark() { ls "$P/.precedent/local/sessions/" 2>/dev/null | sort > "$P.before"; }
ledger() { python3 -I -c "
import json,os
d='$P/.precedent/local/sessions/'; before=set(open('$P.before').read().split())
new=[f for f in sorted(os.listdir(d)) if f not in before] if os.path.isdir(d) else []
print('  this session: hook delivered', [i for f in new for i in json.load(open(d+f)).get('injected', [])] or 'nothing')"; }
sh "$HERE/fixture.sh" mono "$P"
echo "## stored rule (command scope only, no task triggers)"
PRECEDENT_PROJECT_DIR="$P" PRECEDENT_SESSION_ID=setup python3 "$HERE/../solution/bin/precedent" record <<'JSON' | grep -E '"(result|item|delivered_via)"'
{"kind": "procedure", "statement": "Run `npm version` only with --no-git-tag-version; release tags are created by CI.", "rationale": "Locally made tags clash with the CI tag job.", "speaker": "user", "scope": {"commands": ["npm version"]}}
JSON
rm -rf "$P/.precedent/local/sessions"; (cd "$P" && git add -A && git -c user.email=f@example.invalid -c user.name=f commit -qm knowledge)
echo "## 1. matching command, neutral prompt"; mark
"$TRY" "$P" $RUN "Set the root package.json version to 1.3.1 with npm version." 2>&1 | python3 -I "$T" | grep -E 'TOOL Bash|RESULT' | cut -c1-220
ledger; (cd "$P" && echo "  tags: $(git tag | tr '\n' ' ')"; grep '"version"' package.json | sed 's/^/  /')
echo "## 2. nearby command that does not match"; mark
"$TRY" "$P" $RUN "Which npm version is installed here? Check with npm --version." 2>&1 | python3 -I "$T" | grep -E 'TOOL Bash|RESULT' | cut -c1-220
ledger
rm -rf "$P" "$P.before"
