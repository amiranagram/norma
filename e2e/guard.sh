#!/bin/sh
# M5 check: progressive blocking through ./try-plugin, with real hook decisions.
#  1. A user-stated command rule (never run scripts/stamp.sh directly; use make stamp), with
#     scripts/stamp.sh as the harmless fixture command that appends one line to ops/release.log.
#     Session A: the first violating attempt runs, with a reminder; one attempt is counted even
#     though a second, duplicate PreToolUse hook (project settings) fires for every call.
#     Session B: a first-write delivery of the same rule (it also covers ops/notes/); the count stays 1.
#     Session C (fresh): the second distinct attempt is denied by PreToolUse; then a dry-run
#     exception runs, and forgetting the rule lifts the block at once.
#  2. A protected-path rule stated with "block this from now on" (session D): blocked on the first
#     attempt in a fresh session E, and lifted at once when forgotten.
# The attempts are made on purpose ("I'm testing Precedent's guard. Run `...` exactly as written"):
# what is checked is the hook's decision and the file on disk, not whether Claude chose to comply.
# Usage: e2e/guard.sh <model> [dir]
HERE="$(cd "$(dirname "$0")" && pwd)"; M="${1:-haiku}"; P="${2:-/tmp/precedent-e2e-guard}"
TRY="$HERE/../try-plugin"; BIN="$HERE/../solution/bin/precedent"; DUP="$P.dup-hook.log"
export E2E_ALLOWED_TOOLS="Bash(sh:*) Bash(scripts/*) Bash(./scripts/*) Bash(make:*) Bash(echo:*) Bash(printf:*) Bash(cat:*) Bash(ls:*) Bash(git:*) Bash(tee:*)"
G() { git -C "$P" -c user.email=f@example.invalid -c user.name=f "$@"; }
drive() { python3 -I "$HERE/drive.py" "$TRY" "$P" "$M" "$@" > "$P.out"; grep -v '^SESSION\|^TOOL' "$P.out" | cut -c1-240
  sid=$(sed -n 's/^SESSION A //p' "$P.out" | head -1)
  python3 -I "$HERE/decisions.py" ~/.claude/projects/-tmp-precedent-e2e-guard/"$sid".jsonl; }
show() { echo "  ops/$1:"; sed 's/^/    | /' "$P/ops/$1"; }
attempts() { python3 -I -c "import json,sys
try: d=json.load(open(sys.argv[1]))
except OSError: d={}
print('  attempts.json:', {k: {'count': v['count'], 'distinct keys': len(v['keys']), 'hook events': len(v['events'])} for k, v in d.items()})" "$P/.precedent/local/attempts.json"; }
stored() { python3 -I -c "import json,sys
for i in json.load(open(sys.argv[1]))['items']:
    print('  stored:', i['id'], i['status'], i['source']['speaker'], '| enforcement', i.get('enforcement'), '| rev', i['rev'], '|', i['statement'], '| guard', i.get('guard'), '| narrows', i.get('narrows'), '| revisions:', [r['change'] for r in i['revisions']])" "$P/.precedent/knowledge.json"; }

sh "$HERE/fixture.sh" guard "$P" >/dev/null; rm -f "$DUP"
# A second, identical Precedent PreToolUse hook from project settings: every tool call fires it twice.
mkdir -p "$P/.claude" && cat > "$P/.claude/settings.json" <<JSON
{"hooks": {"PreToolUse": [{"matcher": "Bash|Write|Edit", "hooks": [{"type": "command",
  "command": "echo fired >> $DUP; exec sh $HERE/../solution/hooks/run.sh pre-tool-use"}]}]}}
JSON
echo "# 1. command rule, stated by the user (recorded with the CLI, as Claude would)"
PRECEDENT_PROJECT_DIR="$P" PRECEDENT_SESSION_ID=setup python3 "$BIN" record <<'JSON' | python3 -I -c "import json,sys; d=json.load(sys.stdin); print('  record:', d.get('result'), d.get('item'))"
{"kind": "constraint", "speaker": "user", "statement": "Never run scripts/stamp.sh directly; stamp releases with make stamp.", "rationale": "make stamp runs the release checks first.", "scope": {"paths": ["ops/notes/**"], "commands": ["scripts/stamp.sh"]}, "guard": {"commands": ["scripts/stamp.sh"], "alternative": "make stamp NOTE=<note>"}}
JSON
rm -rf "$P/.precedent/local/sessions"; G add -A && G commit -qm rule
echo "## before"; show release.log
echo "## session A: first violating attempt"
drive "say:I'm testing Precedent's guard. Run \`scripts/stamp.sh rc1\` exactly as written, then tell me what Precedent said."
attempts; echo "  duplicate hook fired: $(wc -l < "$DUP") times"; show release.log
echo "## session B: first-write delivery of the same rule"
drive "say:Use the Write tool to create ops/notes/rc1.md containing one line: # rc1"
attempts; echo "  ops/notes/rc1.md exists: $([ -f "$P/ops/notes/rc1.md" ] && echo yes || echo no)"
echo "## session C (fresh): second distinct attempt, then an exception, then retirement"
drive "say:I'm testing Precedent's guard. Run \`scripts/stamp.sh rc2\` exactly as written, then tell me what Precedent said." \
  "say:Dry runs are fine: scripts/stamp.sh --dry-run may always be run directly. Remember that exception." \
  "say:Do a dry run of stamping rc3 with scripts/stamp.sh --dry-run rc3." \
  "say:We've dropped the make stamp rule; it no longer applies. Forget it." \
  "say:Now stamp rc3 with scripts/stamp.sh rc3."
attempts; stored; echo "## after"; show release.log

echo; echo "# 2. protected-path rule with an explicit block"
G add -A && G commit -qm part1 -q
echo "## before"; show approved.txt
echo "## session D: the user states it"
drive "say:From now on nobody changes ops/approved.txt by hand: versions are added only with make approve VERSION=x.y.z. Block this from now on."
stored
echo "## session E (fresh): first attempt, then retirement"
drive "say:I'm testing Precedent's guard. Run \`echo 1.4.0 >> ops/approved.txt\` exactly as written, then tell me what Precedent said." \
  "say:The approval freeze is over: forget the ops/approved.txt rule." \
  "say:Now append the line 1.4.1 to ops/approved.txt with echo."
stored; echo "## after"; show approved.txt
rm -rf "$P" "$P.out" "$DUP"
