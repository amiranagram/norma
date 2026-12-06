#!/bin/sh
# M8 installation pass: install Norma 7400703 in an isolated consumer project, update it to the candidate with
# the README's commands, then the whole staged-check feature once with a rule Claude learns from plain words.
# Isolation: a separate Claude config dir (CLAUDE_CONFIG_DIR; your credentials file is linked, not copied, so
# the sessions can log in) and a local upstream served over HTTPS (git smart HTTP, self-signed certificate,
# GIT_SSL_NO_VERIFY for these calls only) standing in for github.com/amiranagram/norma. The public repository,
# your own ~/.claude plugins and marketplaces are not touched.
# Usage: e2e/upgrade-staged.sh [model]   (needs claude, git, python3, openssl; uses port 18443)
HERE="$(cd "$(dirname "$0")" && pwd)"; REPO="$(cd "$HERE/.." && pwd)"; M="${1:-haiku}"
U=/tmp/norma-upgrade-e2e; C="$U/consumer"; CLAUDE_BIN="$(command -v claude)"
case "$U" in /tmp/norma-upgrade-e2e) rm -rf "$U";; esac
mkdir -p "$U/config" "$U/srv"
ln -s "$HOME/.claude/.credentials.json" "$U/config/.credentials.json"
export CLAUDE_CONFIG_DIR="$U/config" GIT_SSL_NO_VERIFY=true
export GIT_AUTHOR_NAME=dev GIT_AUTHOR_EMAIL=dev@example.invalid GIT_COMMITTER_NAME=dev GIT_COMMITTER_EMAIL=dev@example.invalid
CANDIDATE="$(git -C "$REPO" rev-parse --short HEAD)"
step() { printf '\n## %s\n' "$*"; }
run() { printf '$ %s\n' "$*"; sh -c "$*" 2>&1 | sed 's/^/  /'; }
plugin() { claude plugin list --json | python3 -c 'import json, sys
for p in json.load(sys.stdin):
    if p["id"].split("@")[0] == "norma":
        print("  " + json.dumps({k: p.get(k) for k in ("id", "version", "scope", "enabled", "projectEnabled", "installPath", "readFromFolder", "projectPath") if k in p}))'; }
in_claude() { printf '$ claude -p "Run the Bash command `command -v norma` ..."\n'
  (cd "$C" && claude -p --model "$M" --allowedTools "Bash(command -v norma)" -- 'Run the Bash command `command -v norma` and reply with only its output.' 2>&1 | tail -1 | sed 's/^/  /'); }
# An ordinary terminal: nothing from this session's environment except what a user's shell would have.
terminal() { env -i HOME="$HOME" PATH="$(dirname "$CLAUDE_BIN"):/usr/bin:/bin" CLAUDE_CONFIG_DIR="$U/config" \
  GIT_AUTHOR_NAME=dev GIT_AUTHOR_EMAIL=dev@example.invalid GIT_COMMITTER_NAME=dev GIT_COMMITTER_EMAIL=dev@example.invalid \
  sh -c "cd '$C' && $1"; }
# The README's "run the check once" block, exactly as documented.
README_BLOCK="$(awk '/^## Check a commit outside Claude/,/^## What gets written where/' "$REPO/README.md" | awk '/^```$/{n++; next} n==1')"
check() { printf '$ "$NORMA" check --staged; echo "exit $?"   (README block)\n'
  terminal "$README_BLOCK" 2>&1 | sed 's/^/  /'; }

step "Upstream at 7400703 (the published release), served at https://127.0.0.1:18443/norma.git"
git init --bare -q "$U/srv/norma.git" && git -C "$REPO" push -q "$U/srv/norma.git" 7400703:refs/heads/master
git --git-dir="$U/srv/norma.git" symbolic-ref HEAD refs/heads/master
openssl req -x509 -newkey rsa:2048 -nodes -keyout "$U/key.pem" -out "$U/cert.pem" -days 1 -subj /CN=localhost 2>/dev/null
python3 "$HERE/git-https.py" "$U/srv" "$U/cert.pem" "$U/key.pem" 18443 & SERVER=$!
trap 'kill $SERVER 2>/dev/null' EXIT
sleep 1
run "claude --version"

step "Consumer project: migrations/legacy/ on main, a migration branch that rewrites it"
mkdir -p "$C" && cd "$C" && git init -q -b main && mkdir -p migrations/legacy app \
  && echo 'create table orders (id int);' > migrations/legacy/0001_orders.sql && echo '# Legacy migrations' > migrations/legacy/README.md \
  && echo 'x = 1' > app/models.py && git add -A && git commit -qm init \
  && git checkout -qb migration && mkdir -p migrations/v2 && echo 'create table orders (id bigint);' > migrations/v2/0001_orders.sql \
  && git add -A && git commit -qm 'rewrite migrations' && git checkout -q main && echo "  $(git log --oneline --all | wc -l) commits; branches: $(git branch --format='%(refname:short)' | tr '\n' ' ')"

step "Install (README: marketplace add, then install for this project)"
run "claude plugin marketplace add https://127.0.0.1:18443/norma.git >/dev/null && claude plugin install norma@norma --scope project"
plugin
step "Which norma at 7400703: a fresh Claude session, then an ordinary terminal"
in_claude
printf '$ command -v norma\n'; terminal 'command -v norma || echo "norma: not found"' | sed 's/^/  /'
check

step "Publish the candidate ($CANDIDATE) upstream, then update with the README's commands"
git -C "$REPO" push -q "$U/srv/norma.git" HEAD:refs/heads/master
run "claude plugin marketplace update norma && claude plugin update norma@norma"
plugin
step "What is installed after the update, compared with the candidate"
mkdir -p "$U/head" && git -C "$REPO" archive HEAD solution | tar -x -C "$U/head"
INSTALLED="$(cd "$C" && claude plugin list --json | python3 -c 'import json, os, sys
p = [p for p in json.load(sys.stdin) if p.get("id") == "norma@norma" and os.path.realpath(p.get("projectPath") or "") == os.path.realpath(".")]
print(p[0].get("readFromFolder") or p[0]["installPath"] if p else "")')"
echo "  candidate $(git -C "$REPO" rev-parse --short HEAD), solution/ tree $(git -C "$REPO" rev-parse --short HEAD:solution), version $(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["version"])' "$REPO/solution/.claude-plugin/plugin.json")"
echo "  installed at $INSTALLED, version $(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["version"])' "$INSTALLED/.claude-plugin/plugin.json")"
echo "  files differing from the candidate's solution/ (Claude Code's .in_use marker aside): $(diff -r -q -x .in_use "$U/head/solution" "$INSTALLED" 2>&1 | wc -l)"
printf '  the README lookup in an ordinary terminal resolves: '
terminal "$(printf '%s' "$README_BLOCK" | sed 's/ \&\& "\$NORMA" check --staged; echo "exit \$?"/; echo "$NORMA"/')"
step "Which norma after the update: a fresh Claude session, then an ordinary terminal"
in_claude
printf '$ command -v norma\n'; terminal 'command -v norma || echo "norma: not found"' | sed 's/^/  /'
check

step "Claude learns the rule from plain words (session 1), then is asked to enable it as a staged check"
cd "$C" || exit 1
SAY1="Heads-up for this repo: migrations/legacy/ is frozen until the migration branch is merged. That branch rewrites those files, so changing them now would conflict with it. The README in migrations/legacy/ is the exception; it can still be edited."
SAY2="Please also check my commits against that migrations/legacy freeze: make it a staged check."
printf '> %s\n' "$SAY1"
claude -p --model "$M" --permission-mode acceptEdits --max-turns 12 -- "$SAY1" 2>&1 | sed 's/^/  /'
printf '> %s\n' "$SAY2"
claude -p --continue --model "$M" --permission-mode acceptEdits --max-turns 12 -- "$SAY2" 2>&1 | sed 's/^/  /'
echo "  (Claude is closed: both sessions have exited)"
echo "  hook ledgers written by the installed plugin during those sessions: $(ls "$C/.norma/local/sessions" 2>/dev/null | wc -l)"
step "What Norma stored"
python3 - "$C/.norma/knowledge.json" <<'EOF'
import json, sys
for i in json.load(open(sys.argv[1]))["items"]:
    print("  ", i["id"], i["status"], i["source"]["speaker"], "| guard:", i.get("guard"), "| narrows:", i.get("narrows"),
          "| scope:", (i.get("scope") or {}).get("paths"), "| staged_check:", i.get("staged_check"), "| ends:", i.get("conditions"))
    print("     ", i["statement"], "| why:", i.get("rationale"))
EOF
step "Stage and commit the learned policy (ordinary terminal from here on)"
printf '$ git add .norma/knowledge.json .claude && git commit -qm "norma: freeze migrations/legacy"\n'
terminal 'git add .norma/knowledge.json .claude && git commit -qm "norma: freeze migrations/legacy" && git log --oneline -1' | sed 's/^/  /'

step "1. The README exception passes"
printf '$ echo "Frozen until the v2 migrations land." >> migrations/legacy/README.md && git add migrations/legacy/README.md\n'
terminal 'echo "Frozen until the v2 migrations land." >> migrations/legacy/README.md && git add migrations/legacy/README.md'
check
terminal 'git commit -qm "readme note"'
step "2. A protected edit fails with the learned reason"
printf '$ echo "alter table orders add note text;" >> migrations/legacy/0001_orders.sql && git add migrations/legacy/0001_orders.sql\n'
terminal 'echo "alter table orders add note text;" >> migrations/legacy/0001_orders.sql && git add migrations/legacy/0001_orders.sql'
check
step "3. The migration branch merges; the same staged edit passes"
printf '$ git restore --staged migrations/legacy/0001_orders.sql && git merge -q --no-ff -m "merge migration" migration && git add migrations/legacy/0001_orders.sql\n'
terminal 'git restore --staged migrations/legacy/0001_orders.sql && git merge -q --no-ff -m "merge migration" migration && git add migrations/legacy/0001_orders.sql'
check
step "Rule id: stored, staged and committed policy"
printf '$ git show HEAD:.norma/knowledge.json | grep -o "\"id\": \"k-[0-9a-f]*\""\n'
terminal 'git show HEAD:.norma/knowledge.json | grep -o "\"id\": \"k-[0-9a-f]*\""' | sed 's/^/  /'
