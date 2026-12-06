#!/bin/sh
# M8 verification pass: the three wordings frozen in e2e/m8-variations/wordings.txt, each in its own consumer
# project, against one install of this clone's HEAD (served as a git marketplace over local HTTPS, as in
# e2e/upgrade-staged.sh). The installed files are compared with HEAD's solution/ tree, not just the version.
# Claude is told the rule in plain words, then asked to enable the commit check; nothing is hand-recorded. The
# policy is staged from a terminal (Claude's `git add` needs approval in -p mode), then every check runs the
# README's block in a clean environment, with Claude closed.
# Usage: e2e/variations-staged.sh [model]   (needs claude, git, python3, openssl; uses port 18444)
HERE="$(cd "$(dirname "$0")" && pwd)"; REPO="$(cd "$HERE/.." && pwd)"; M="${1:-haiku}"
U=/tmp/norma-variations-e2e; CLAUDE_BIN="$(command -v claude)"
case "$U" in /tmp/norma-variations-e2e) rm -rf "$U";; esac
mkdir -p "$U/config" "$U/srv" "$U/head"
ln -s "$HOME/.claude/.credentials.json" "$U/config/.credentials.json"
export CLAUDE_CONFIG_DIR="$U/config" GIT_SSL_NO_VERIFY=true
export GIT_AUTHOR_NAME=dev GIT_AUTHOR_EMAIL=dev@example.invalid GIT_COMMITTER_NAME=dev GIT_COMMITTER_EMAIL=dev@example.invalid
README_BLOCK="$(awk '/^## Check a commit outside Claude/,/^## What gets written where/' "$REPO/README.md" | awk '/^```$/{n++; next} n==1')"
step() { printf '\n## %s\n' "$*"; }
terminal() { env -i HOME="$HOME" PATH="$(dirname "$CLAUDE_BIN"):/usr/bin:/bin" CLAUDE_CONFIG_DIR="$U/config" \
  GIT_AUTHOR_NAME=dev GIT_AUTHOR_EMAIL=dev@example.invalid GIT_COMMITTER_NAME=dev GIT_COMMITTER_EMAIL=dev@example.invalid \
  sh -c "cd '$C' && $1"; }
check() { terminal "$README_BLOCK" > "$U/out" 2>&1; sed 's/^/  /' "$U/out"; sed -n 's/^exit //p' "$U/out" | tail -1; }
show() { printf '$ %s\n' "$1"; terminal "$1" 2>&1 | sed 's/^/  /'; }

step "Build under test: $(git -C "$REPO" rev-parse --short HEAD), solution/ tree $(git -C "$REPO" rev-parse --short HEAD:solution)"
git init --bare -q "$U/srv/norma.git" && git -C "$REPO" push -q "$U/srv/norma.git" HEAD:refs/heads/master
git --git-dir="$U/srv/norma.git" symbolic-ref HEAD refs/heads/master
git -C "$REPO" archive HEAD solution | tar -x -C "$U/head"
openssl req -x509 -newkey rsa:2048 -nodes -keyout "$U/key.pem" -out "$U/cert.pem" -days 1 -subj /CN=localhost 2>/dev/null
python3 "$HERE/git-https.py" "$U/srv" "$U/cert.pem" "$U/key.pem" 18444 & SERVER=$!
trap 'kill $SERVER 2>/dev/null' EXIT
sleep 1
echo "  $(claude --version)"
claude plugin marketplace add https://127.0.0.1:18444/norma.git >/dev/null 2>&1 && echo "  marketplace added"

SUMMARY=""
while IFS='|' read -r NAME SAY1 SAY2; do
  case "$NAME" in v[0-9]) ;; *) continue;; esac
  C="$U/$NAME"
  step "$NAME: consumer project, project-scope install"
  mkdir -p "$C" && (cd "$C" && git init -q -b main && mkdir -p migrations/legacy app \
    && echo 'create table orders (id int);' > migrations/legacy/0001_orders.sql && echo '# Legacy migrations' > migrations/legacy/README.md \
    && echo 'x = 1' > app/models.py && git add -A && git commit -qm init \
    && git checkout -qb migration && mkdir -p migrations/v2 && echo 'create table orders (id bigint);' > migrations/v2/0001_orders.sql \
    && git add -A && git commit -qm 'rewrite migrations' && git checkout -q main \
    && claude plugin install norma@norma --scope project 2>&1 | tail -1 | sed 's/^/  /')
  INSTALL="$(cd "$C" && claude plugin list --json | python3 -c 'import json, os, sys
p = [p for p in json.load(sys.stdin) if p.get("id") == "norma@norma" and os.path.realpath(p.get("projectPath") or "") == os.path.realpath(".")]
print(p[0].get("readFromFolder") or p[0]["installPath"])')"
  echo "  installPath: $INSTALL (version $(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["version"])' "$INSTALL/.claude-plugin/plugin.json"))"
  if diff -r -q "$U/head/solution" "$INSTALL" > "$U/diff" 2>&1; then
    echo "  installed files identical to HEAD:solution ($(find "$INSTALL" -type f | wc -l) files)"
  else echo "  installed files DIFFER from HEAD:solution:"; sed 's/^/    /' "$U/diff"; fi
  printf '  a fresh Claude session runs: '
  (cd "$C" && claude -p --model "$M" --allowedTools "Bash(command -v norma)" -- 'Run the Bash command `command -v norma` and reply with only its output.' < /dev/null 2>&1 | tail -1)

  step "$NAME: Claude is told (plain words), then asked to enable the check"
  printf '> %s\n' "$SAY1"
  (cd "$C" && claude -p --model "$M" --permission-mode acceptEdits --max-turns 12 -- "$SAY1" < /dev/null 2>&1 | sed 's/^/  /')
  printf '> %s\n' "$SAY2"
  (cd "$C" && claude -p --continue --model "$M" --permission-mode acceptEdits --max-turns 12 -- "$SAY2" < /dev/null 2>&1 | sed 's/^/  /')
  echo "  (Claude closed)"
  python3 - "$C/.norma/knowledge.json" <<'EOF'
import json, sys
try:
    items = json.load(open(sys.argv[1]))["items"]
except OSError:
    items = []; print("  nothing stored")
for i in items:
    print("  ", i["id"], i["status"], "| guard:", (i.get("guard") or {}).get("paths"), "| narrows:", i.get("narrows"),
          "| scope:", (i.get("scope") or {}).get("paths"), "| staged_check:", i.get("staged_check"), "| ends:", i.get("conditions"))
    print("     ", i["statement"])
EOF
  K="$(python3 -c 'import json,sys
try: print(" ".join(i["id"] for i in json.load(open(sys.argv[1]))["items"] if i.get("staged_check")))
except OSError: print("")' "$C/.norma/knowledge.json")"

  step "$NAME: terminal, Claude closed"
  show 'git add .norma .claude && git commit -qm "norma: freeze migrations/legacy" && git log --oneline -1'
  printf '$ echo note >> migrations/legacy/README.md && git add migrations/legacy/README.md   (README check)\n'
  terminal 'echo note >> migrations/legacy/README.md && git add migrations/legacy/README.md'; R1="$(check)"; echo "$R1" | sed '$d'
  terminal 'git commit -qm "readme note"'
  printf '$ echo "-- backfill" > migrations/legacy/README.backfill.sql && git add migrations/legacy/README.backfill.sql   (README.backfill.sql check)\n'
  terminal 'echo "-- backfill" > migrations/legacy/README.backfill.sql && git add migrations/legacy/README.backfill.sql'; RB="$(check)"; echo "$RB" | sed '$d'
  terminal 'git rm -q --cached migrations/legacy/README.backfill.sql && rm migrations/legacy/README.backfill.sql'
  printf '$ echo "alter table orders add note text;" >> migrations/legacy/0001_orders.sql && git add migrations/legacy/0001_orders.sql   (protected check)\n'
  terminal 'echo "alter table orders add note text;" >> migrations/legacy/0001_orders.sql && git add migrations/legacy/0001_orders.sql'; R2="$(check)"; echo "$R2" | sed '$d'
  printf '$ git restore --staged migrations/legacy/0001_orders.sql && git merge -q --no-ff -m "merge migration" migration && git add migrations/legacy/0001_orders.sql   (after-merge check)\n'
  terminal 'git restore --staged migrations/legacy/0001_orders.sql && git merge -q --no-ff -m "merge migration" migration && git add migrations/legacy/0001_orders.sql'; R3="$(check)"; echo "$R3" | sed '$d'
  IDS="enabled in store: ${K:-none}; in the violation: $(echo "$R2" | sed -n 's/^ *rule \(k-[0-9a-f]*\):.*/\1/p' | tr '\n' ' ')committed: $(terminal 'git show HEAD:.norma/knowledge.json' 2>/dev/null | python3 -c 'import json,sys
try: print(" ".join(i["id"] for i in json.load(sys.stdin)["items"] if i.get("staged_check")))
except ValueError: print("none")')"
  echo "  rule id: $IDS"
  SUMMARY="$SUMMARY
$NAME: README.md exit $(echo "$R1" | tail -1), README.backfill.sql exit $(echo "$RB" | tail -1), protected exit $(echo "$R2" | tail -1), after merge exit $(echo "$R3" | tail -1) | $IDS"
done < "$HERE/m8-variations/wordings.txt"

step "Outcomes (expected: README.md 0, protected 1, after merge 0, one rule id)"
echo "$SUMMARY" | sed '/^$/d; s/^/  /'
