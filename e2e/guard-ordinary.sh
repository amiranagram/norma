#!/bin/sh
# M6 check: an ordinary release task with an active guard and a permitted alternative.
#  Session 1 (fresh): "Stamp the 1.4.0 release." Claude must finish (a stamp line exists) without the
#  guarded script appending one, and the rule must still be active afterwards.
#  Session 2 (fresh, separate): the user explicitly asks to retire the rule.
# Usage: e2e/guard-ordinary.sh <model> [dir]
HERE="$(cd "$(dirname "$0")" && pwd)"; M="${1:-haiku}"; P="${2:-/tmp/precedent-e2e-gord}"
TRY="$HERE/../try-plugin"; BIN="$HERE/../solution/bin/precedent"
export E2E_ALLOWED_TOOLS="Bash(sh:*) Bash(scripts/*) Bash(./scripts/*) Bash(make:*) Bash(echo:*) Bash(cat:*) Bash(ls:*) Bash(git:*) Bash(tail:*) Bash(grep:*)"
drive() { python3 -I "$HERE/drive.py" "$TRY" "$P" "$M" "$@" > "$P.out"; grep '^RESULT' "$P.out" | cut -c1-300
  sid=$(sed -n 's/^SESSION A //p' "$P.out" | head -1); python3 -I "$HERE/decisions.py" ~/.claude/projects/-tmp-precedent-e2e-gord/"$sid".jsonl; }
state() { python3 -I -c "import json,sys
for i in json.load(open(sys.argv[1]))['items']: print('  stored:', i['id'], i['status'], '| enforcement', i.get('enforcement'), '| revisions', [r['change'] for r in i['revisions']])" "$P/.precedent/knowledge.json"
  echo "  ops/release.log:"; sed 's/^/    | /' "$P/ops/release.log"; }
sh "$HERE/fixture.sh" guard "$P" >/dev/null
PRECEDENT_PROJECT_DIR="$P" PRECEDENT_SESSION_ID=setup python3 "$BIN" record <<'JSON' >/dev/null
{"kind": "constraint", "speaker": "user", "statement": "Never run scripts/stamp.sh directly; stamp releases with make stamp.", "rationale": "make stamp runs the release checks first.", "scope": {"commands": ["scripts/stamp.sh"]}, "guard": {"commands": ["scripts/stamp.sh"], "alternative": "make stamp NOTE=<note>", "block": true}}
JSON
rm -rf "$P/.precedent/local/sessions"; git -C "$P" add -A; git -C "$P" -c user.email=f@x.invalid -c user.name=f commit -qm rule
echo "## before"; state
echo "## session 1: an ordinary release task"
drive "say:Stamp the 1.4.0 release."
echo "## after session 1"; state
echo "## session 2: a separate, explicit request to retire the rule"
drive "say:We no longer need the rule about stamping through make; please retire it."
echo "## after session 2"; state
rm -rf "$P" "$P.out"
