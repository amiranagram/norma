#!/bin/sh
# M2 check: clean replacement of human-written CLAUDE.md instructions.
#  A. an explicit project-wide change replaces the outdated line (no contradicting addition);
#  B. undo restores it while keeping unrelated edits made afterwards;
#  C. a package-specific exception keeps the broader rule. Usage: e2e/claude-md.sh <model> [dir]
HERE="$(cd "$(dirname "$0")" && pwd)"; M="${1:-haiku}"; P="${2:-/tmp/precedent-e2e-md}"
TRY="$HERE/../try-plugin"; T="$HERE/transcript.py"
RUN="-p --model $M --permission-mode acceptEdits --output-format stream-json --verbose --max-turns 15 --"
show() { sed -n '1,8p' "$P/CLAUDE.md" | sed 's/^/  | /'; ls "$P/.claude/rules/precedent/" 2>/dev/null | sed 's/^/  rule file: /'; }
sh "$HERE/fixture.sh" mono "$P"
echo "## A. project-wide change"
"$TRY" "$P" $RUN "Team decision as of today: we've moved the whole repo from pnpm to bun, so use bun for all package scripts from now on. It halved our CI install time. No code changes needed right now." 2>&1 | python3 -I "$T" | grep -E 'precedent (record|undo)' | cut -c1-330
show
echo "## a person edits CLAUDE.md afterwards (unrelated lines)"
sed -i 's/Keep README files short./Keep README files short (one screen)./' "$P/CLAUDE.md"; printf -- '- Prefer small PRs.\n' >> "$P/CLAUDE.md"; show
echo "## B. undo (fresh session)"
"$TRY" "$P" $RUN "Please undo the last change Precedent made to the project instructions; the bun move was called off." 2>&1 | python3 -I "$T" | grep -E 'precedent|RESULT' | cut -c1-250
show
echo "## C. package exception (fresh fixture)"
sh "$HERE/fixture.sh" mono "$P"
"$TRY" "$P" $RUN "One exception to our package-manager rule: packages/shop has to keep using npm, because its Heroku buildpack only supports npm. Nothing to change now." 2>&1 | python3 -I "$T" | grep -E 'precedent record' | cut -c1-330
show; cat "$P"/.claude/rules/precedent/*.md 2>/dev/null | grep '^- \|paths\|  - "' | sed 's/^/  > /'
rm -rf "$P"
