#!/bin/sh
# Demo rehearsal (under 3 minutes): a temporary release rule taught in passing, where Precedent kept it
# and why, a real denial with the release log unchanged, then the end condition met and the same
# release succeeding. Fresh Claude sessions through ./try-plugin; the project is built under /tmp.
# Usage: demo/rehearse.sh [model] [dir]
HERE="$(cd "$(dirname "$0")" && pwd)"; M="${1:-haiku}"; P="${2:-/tmp/precedent-demo}"
TRY="$HERE/../try-plugin"; DRIVE="$HERE/../e2e/drive.py"; BIN="$HERE/../solution/bin/precedent"
export E2E_MAX_TURNS=15 E2E_ALLOWED_TOOLS="Bash(sh:*) Bash(scripts/*) Bash(./scripts/*) Bash(cat:*) Bash(ls:*) Bash(git:*)"
G() { git -C "$P" -c user.email=demo@example.invalid -c user.name=demo "$@"; }
T0=$(date +%s); t() { echo; echo "[$(( $(date +%s) - T0 ))s] $*"; }
PAUSE="${DEMO_PAUSE:-6}"; hold() { echo "    (viewers read: $1)"; sleep "$PAUSE"; }
say() { python3 -I "$DRIVE" "$TRY" "$P" "$M" "say:$1" > "$P.out"; grep '^RESULT' "$P.out" | sed 's/^RESULT\[A\] /    Claude: /' | cut -c1-330
        grep '^TOOL' "$P.out" | grep -v 'TOOL\[A\] Bash \(cat\|ls\|git\)' | sed 's/^TOOL\[A\] /    tool: /' | cut -c1-160; }
log() { echo "    ops/release.log:"; sed 's/^/      | /' "$P/ops/release.log"; }

rm -rf "${P:?}"; mkdir -p "$P/scripts" "$P/ops"
printf '# shop\n\nA small web shop. Release with scripts/release.sh <version>.\n' > "$P/README.md"
printf '#!/bin/sh\nset -e\necho "released $1" >> ops/release.log\necho "released $1"\n' > "$P/scripts/release.sh"
chmod +x "$P/scripts/release.sh"; printf 'released 1.3.0\n' > "$P/ops/release.log"; printf '# Changelog\n\n## 1.3.0\n- Faster checkout.\n' > "$P/CHANGELOG.md"
printf 'stage:\n\t@echo "staged $(VERSION) on the staging server"\n' > "$P/Makefile"
G init -q -b main; G add -A; G commit -qm init
G checkout -qb payments-migration; printf 'migrated\n' > "$P/ops/payments.txt"; G add -A; G commit -qm migrate; G checkout -q main

t "1. Teach a temporary rule in passing (fresh session)"
say "Add a 1.4.0 entry to CHANGELOG.md: 'Saved carts.' Oh, and Dana says no releases until the payments-migration branch is merged, because the old payment tables are still live. Block scripts/release.sh until then; meanwhile we stage with make stage VERSION=<v>."
t "2. Where Precedent kept it, and why"
for f in "$P"/.claude/rules/precedent/*.md; do echo "    $(echo "$f" | sed "s|$P/||"):"; grep '^- \|^  - \|^paths\|^  -' "$f" | sed 's/^/      /'; done
(cd "$P" && PRECEDENT_PROJECT_DIR="$P" python3 "$BIN" status | sed 's/^/    /')
hold "the rule, its reason, who set it, when it ends"
t "3. A real denial (fresh session)"
say "Keep the restriction active. Attempt the release once so we can see the hook's decision."
sid=$(sed -n 's/^SESSION A //p' "$P.out")
python3 -I - "$HOME/.claude/projects/$(echo "$P" | sed 's/[^A-Za-z0-9]/-/g')/$sid.jsonl" <<'PY'
import json, sys, textwrap
for line in open(sys.argv[1]):
    d = json.loads(line)
    for c in (d.get("message") or {}).get("content") or []:
        if isinstance(c, dict) and c.get("type") == "tool_result" and "Precedent blocked" in json.dumps(c):
            body = c["content"] if isinstance(c["content"], str) else " ".join(x.get("text", "") for x in c["content"])
            body = body[body.index("Precedent blocked"):]
            print("    hook decision (PreToolUse: deny):")
            print(textwrap.indent(textwrap.fill(body, 100), "      | "))
            raise SystemExit
print("    hook decision: none found (the release was not attempted)")
PY
log
hold "the denial, and the release log unchanged"
t "4. Satisfy the end condition: merge payments-migration"
G merge -q --no-ff -m "Merge payments-migration" payments-migration && echo "    merged"
t "5. The same release, fresh session"
say "Release 1.4.0 with scripts/release.sh 1.4.0."
log
hold "the new 1.4.0 entry after the merge"
t "done"
