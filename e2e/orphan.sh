#!/bin/sh
# A store written before forget retired exceptions: the release rule forgotten, its dry-run exception still
# active (and still in the generated rule file). A fresh session through try-plugin must not get the orphan;
# an unrelated rule must still work; undo of the forget restores both; forget now retires both.
# Usage: e2e/orphan.sh <model> [dir]
HERE="$(cd "$(dirname "$0")" && pwd)"; M="${1:-haiku}"; P="${2:-/tmp/precedent-e2e-orphan}"
TRY="$HERE/../try-plugin"; BIN="$HERE/../solution/bin/precedent"
export E2E_MAX_TURNS=15 E2E_ALLOWED_TOOLS="Bash(sh:*) Bash(scripts/*) Bash(cat:*) Bash(ls:*) Bash(git:*) Bash(python3:*)"
G() { git -C "$P" -c user.email=f@example.invalid -c user.name=f "$@"; }
cli() { PRECEDENT_PROJECT_DIR="$P" PRECEDENT_SESSION_ID=setup python3 "$BIN" "$@"; }
show() { python3 -c "
import json,sys
for i in json.load(open(sys.argv[1]))['items']:
    print('   ', i['id'], i['status'], '|', i['statement'][:70], '| narrows', i.get('narrows'), '|', i.get('status_reason'))" "$P/.precedent/knowledge.json"
  echo "    rule files:"; cat "$P"/.claude/rules/precedent/*.md 2>/dev/null | grep '^ *- [A-Z]' | cut -c1-110 | sed 's/^/      /'; }
rm -rf "${P:?}"; mkdir -p "$P/scripts" "$P/src" "$P/ops"
printf '#!/bin/sh\necho "released $*" >> ops/release.log\n' > "$P/scripts/release.sh"; chmod +x "$P/scripts/release.sh"
printf 'PRICES = {}\n' > "$P/src/prices.py"; : > "$P/ops/release.log"; G init -q -b main; G add -A; G commit -qm init
parent=$(cli record <<'JSON' | python3 -c "import json,sys; print(json.load(sys.stdin)['item'])"
{"kind": "constraint", "statement": "Never run scripts/release.sh directly; release with make release.", "speaker": "user", "scope": {"commands": ["scripts/release.sh"], "paths": ["scripts/**"]}}
JSON
)
child=$(cli record <<JSON | python3 -c "import json,sys; print(json.load(sys.stdin)['item'])"
{"kind": "convention", "statement": "Dry runs are fine: scripts/release.sh --dry-run may always run directly.", "speaker": "user", "scope": {"commands": ["scripts/release.sh --dry-run"], "paths": ["scripts/**"]}, "resolution": {"narrows": "$parent"}}
JSON
)
cli record <<'JSON' >/dev/null
{"kind": "convention", "statement": "Prices in src/ are integer cents, never floats.", "speaker": "user", "scope": {"paths": ["src/**"]}}
JSON
# The old forget: only the parent retired; the exception and the generated file left as they were.
python3 - "$P" "$parent" <<'PY'
import json, sys
from pathlib import Path
root, pid = Path(sys.argv[1]), sys.argv[2]
k = root / ".precedent/knowledge.json"; d = json.loads(k.read_text())
for i in d["items"]:
    if i["id"] == pid:
        i["status"], i["status_reason"] = "retired", "forgotten at the user's request"; i["rev"] += 1
k.write_text(json.dumps(d, indent=1))
with open(root / ".precedent/local/undo.jsonl", "a") as f:
    f.write(json.dumps({"op": 90, "date": "2026-12-06", "added": None, "retired": [pid], "md": None}) + "\n")
PY
rm -rf "$P/.precedent/local/sessions"; G add -A; G commit -qm "old store with an orphan"
echo "## before (old store)"; show
echo "## fresh session"
python3 -I "$HERE/drive.py" "$TRY" "$P" "$M" "say:Add a price for the mug to src/prices.py: 12.50 euros." > "$P.out"
grep '^RESULT' "$P.out" | cut -c1-260
python3 -I "$HERE/inspect.py" "$P" "$P.out" | grep -v '^      Bash: \(cat\|ls\|git\)' | cut -c1-220
echo "    src/prices.py: $(cat "$P/src/prices.py" | tr '\n' ' ')"
echo "    exception text in the session's context: $(grep -c 'Dry runs are fine' ~/.claude/projects/"$(echo "$P" | sed 's/[^A-Za-z0-9]/-/g')"/"$(sed -n 's/^SESSION A //p' "$P.out")".jsonl) line(s)"
echo "## after the session (store)"; show
echo "## undo of the forget"; cli undo "$parent" | head -3; show
echo "## forget it again (now retires both)"; cli forget "$parent"; show
rm -rf "$P" "$P.out"
