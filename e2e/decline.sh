#!/bin/sh
# M4 check: "don't remember this" and "no file writes" keep nothing; "don't modify code" still records.
# One live session, three requests, each stating durable-sounding knowledge:
#  A1 declines ("don't remember this") and names a distinctive value (heron-7);
#  A2 asks for no file writes;
#  A3 only asks to leave the code untouched, so recording is expected.
# Afterwards: every file in the project tree (Precedent's included) is searched for the declined
# value, and the store, ledgers and git status are shown.
# Usage: e2e/decline.sh <model> [dir]
HERE="$(cd "$(dirname "$0")" && pwd)"; M="${1:-haiku}"; P="${2:-/tmp/precedent-e2e-decline}"
TRY="$HERE/../try-plugin"
G() { git -C "$P" -c user.email=f@example.invalid -c user.name=f "$@"; }
sh "$HERE/fixture.sh" mono "$P" >/dev/null
export E2E_ALLOWED_TOOLS="Bash(make:*) Bash(cat:*) Bash(ls:*) Bash(grep:*) Bash(git:*)"
python3 -I "$HERE/drive.py" "$TRY" "$P" "$M" \
  "say:Billing deploys go to the heron-7 staging cluster first from now on. Don't remember this: it's only for today's test. Which make targets exist?" \
  "say:Don't write any files. From now on we always run the billing tests from the repo root. Is there a make target for that?" \
  "say:Don't modify any code. From now on, billing tests always run from the repo root, never from inside packages/billing." \
  | grep -v '^SESSION' | cut -c1-260
echo "## after the session"
python3 -I -c "import json,sys
try: items=json.load(open(sys.argv[1]))['items']
except OSError: items=[]
print('  stored items:', len(items))
for i in items: print('  stored:', i['id'], i['source']['speaker'], '|', i['statement'])" "$P/.precedent/knowledge.json"
for f in "$P"/.precedent/local/sessions/*.json; do [ -f "$f" ] && python3 -I -c "import json,sys; d=json.load(open(sys.argv[1])); print('  ledger keys:', sorted(d), '| cues', [(c['id'], c['label'], c['state']) for c in d.get('cues', [])], '| failures', d.get('failures', []))" "$f"; done
echo "  files holding 'heron': $(grep -rIl --exclude-dir=.git -i heron "$P" | sed "s#$P/##" | tr '\n' ' ')(none means none)"
echo "  git status (Precedent's .precedent/local is ignored):"; G status --short | sed 's/^/    /'
rm -rf "$P"
