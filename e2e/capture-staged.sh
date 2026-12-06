#!/bin/sh
# M8 policy-capture pass: the cases in e2e/m8-variations/capture-cases.txt (v1-v3 replayed, two negative controls,
# one fresh case), each in its own consumer project, against one install of this clone's HEAD (a git marketplace
# over local HTTPS; installed files compared with HEAD:solution). Per case: two turns in plain words; if the stored
# policy is not the expected one and Claude's reply asks something, the case's one fixed clarifying answer; then
# the persisted policy is classified, Claude is closed, the policy is committed from a terminal, and the README's
# check block runs in a clean environment for the allowed file, a similarly named protected file and an ordinary
# protected edit. Outcomes: immediate success, success after clarification, incorrect policy, not activated.
# Usage: e2e/capture-staged.sh [model]   (needs claude, git, python3, openssl; uses port 18445)
HERE="$(cd "$(dirname "$0")" && pwd)"; REPO="$(cd "$HERE/.." && pwd)"; M="${1:-haiku}"
U=/tmp/norma-capture-e2e; CLAUDE_BIN="$(command -v claude)"; CASES="$HERE/m8-variations/capture-cases.txt"
# RESUME_CHECKS=1: only step 3, on the consumers and sessions a run already left in $U (no new Claude sessions).
if [ -z "${RESUME_CHECKS:-}" ]; then
case "$U" in /tmp/norma-capture-e2e) rm -rf "$U";; esac
mkdir -p "$U/config" "$U/srv" "$U/head"
ln -s "$HOME/.claude/.credentials.json" "$U/config/.credentials.json"
fi
export CLAUDE_CONFIG_DIR="$U/config" GIT_SSL_NO_VERIFY=true
export GIT_AUTHOR_NAME=dev GIT_AUTHOR_EMAIL=dev@example.invalid GIT_COMMITTER_NAME=dev GIT_COMMITTER_EMAIL=dev@example.invalid
README_BLOCK="$(awk '/^## Check a commit outside Claude/,/^## What gets written where/' "$REPO/README.md" | awk '/^```$/{n++; next} n==1')"
step() { printf '\n## %s\n' "$*"; }
terminal() { env -i HOME="$HOME" PATH="$(dirname "$CLAUDE_BIN"):/usr/bin:/bin" CLAUDE_CONFIG_DIR="$U/config" \
  GIT_AUTHOR_NAME=dev GIT_AUTHOR_EMAIL=dev@example.invalid GIT_COMMITTER_NAME=dev GIT_COMMITTER_EMAIL=dev@example.invalid \
  sh -c "cd '$1' && $2"; }
policy() { python3 - "$1/.norma/knowledge.json" <<'EOF'
import json, sys
try:
    items = json.load(open(sys.argv[1]))["items"]
except (OSError, ValueError):
    items = []
on = [i for i in items if i.get("staged_check") and i["status"] == "active"]
exc = sorted(p for i in items if on and i["status"] == "active" and i.get("narrows") == on[0]["id"] for p in (i.get("scope") or {}).get("paths", []))
print("enabled=" + ("yes" if on else "no"), "rule=" + (on[0]["id"] if on else "-"), "exceptions=" + (",".join(exc) or "-"))
EOF
}
asked() { tail -n 12 "$1" | grep -q '?'; }

if [ -z "${RESUME_CHECKS:-}" ]; then
step "Build under test: $(git -C "$REPO" rev-parse --short HEAD), solution/ tree $(git -C "$REPO" rev-parse --short HEAD:solution)"
git init --bare -q "$U/srv/norma.git" && git -C "$REPO" push -q "$U/srv/norma.git" HEAD:refs/heads/master
git --git-dir="$U/srv/norma.git" symbolic-ref HEAD refs/heads/master
git -C "$REPO" archive HEAD solution | tar -x -C "$U/head"
openssl req -x509 -newkey rsa:2048 -nodes -keyout "$U/key.pem" -out "$U/cert.pem" -days 1 -subj /CN=localhost 2>/dev/null
python3 "$HERE/git-https.py" "$U/srv" "$U/cert.pem" "$U/key.pem" 18445 & SERVER=$!
trap 'kill $SERVER 2>/dev/null' EXIT
sleep 1
echo "  $(claude --version)"
claude plugin marketplace add https://127.0.0.1:18445/norma.git >/dev/null 2>&1 && echo "  marketplace added"

# 1. consumers and installs (sequential: one plugin config)
grep -v '^#' "$CASES" | while IFS='|' read -r NAME LAYOUT REST; do
  C="$U/$NAME"; mkdir -p "$C"
  (cd "$C" && git init -q -b main
   case "$LAYOUT" in
     seeds) mkdir -p db/seeds app && echo 'insert into users values (1);' > db/seeds/001_users.sql && echo '# Seed notes' > db/seeds/NOTES.md \
            && echo 'x = 1' > app/models.py && git add -A && git commit -qm init && git checkout -qb seed-rework \
            && echo 'insert into users values (1, 2);' > db/seeds/001_users.sql && git commit -qam 'regenerate seeds' && git checkout -q main;;
     *) mkdir -p migrations/legacy app && echo 'create table orders (id int);' > migrations/legacy/0001_orders.sql \
            && echo '# Legacy migrations' > migrations/legacy/README.md && echo 'x = 1' > app/models.py \
            && { [ "$LAYOUT" = legacy2 ] && echo 'old notes' > migrations/legacy/README.txt || true; } \
            && git add -A && git commit -qm init && git checkout -qb migration && mkdir -p migrations/v2 \
            && echo 'create table orders (id bigint);' > migrations/v2/0001_orders.sql && git add -A && git commit -qm 'rewrite migrations' && git checkout -q main;;
   esac
   claude plugin install norma@norma --scope project >/dev/null 2>&1)
  INSTALL="$(cd "$C" && claude plugin list --json | python3 -c 'import json, os, sys
p = [p for p in json.load(sys.stdin) if p.get("id") == "norma@norma" and os.path.realpath(p.get("projectPath") or "") == os.path.realpath(".")]
print(p[0].get("readFromFolder") or p[0]["installPath"] if p else "")')"
  D="$(diff -r -q -x .in_use "$U/head/solution" "$INSTALL" 2>&1 | wc -l)"
  echo "  $NAME ($LAYOUT): $INSTALL, version $(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["version"])' "$INSTALL/.claude-plugin/plugin.json"), files differing from HEAD:solution (Claude Code's .in_use marker aside): $D"
done

# 2. Claude sessions, one background job per case
# The wait is inside the pipeline's subshell, so it waits for the case jobs only (not the HTTPS server).
grep -v '^#' "$CASES" | { while IFS='|' read -r NAME LAYOUT SAY1 SAY2 CLARIFY EXPECT ALLOWED SIMILAR PROTECTED EXCEPTIONS; do
  C="$U/$NAME"
  ( cd "$C" || exit 1
    { printf '> %s\n' "$SAY1"; claude -p --model "$M" --permission-mode acceptEdits --max-turns 14 -- "$SAY1" < /dev/null 2>&1 | grep -v 'no stdin data' | sed 's/^/  /'
      printf '> %s\n' "$SAY2"; claude -p --continue --model "$M" --permission-mode acceptEdits --max-turns 14 -- "$SAY2" < /dev/null 2>&1 | grep -v 'no stdin data' | sed 's/^/  /'; } > "$U/$NAME.turns" 2>&1
    P="$(policy "$C")"
    if [ "$EXPECT" = yes ]; then WANT="enabled=yes exceptions=$EXCEPTIONS"; else WANT="enabled=no"; fi
    ok() { case "$EXPECT" in yes) echo "$1" | grep -q "enabled=yes" && echo "$1" | grep -q "exceptions=$EXCEPTIONS\$";; *) echo "$1" | grep -q "enabled=no";; esac; }
    if ! ok "$P" && asked "$U/$NAME.turns"; then
      { printf '> %s   (the one clarifying answer)\n' "$CLARIFY"; claude -p --continue --model "$M" --permission-mode acceptEdits --max-turns 14 -- "$CLARIFY" < /dev/null 2>&1 | grep -v 'no stdin data' | sed 's/^/  /'; } >> "$U/$NAME.turns" 2>&1
      echo clarified > "$U/$NAME.clarified"
    fi ) &
done; wait; }
echo "  (all Claude sessions have exited)"
fi

# 3. classify the persisted policy, then the terminal checks
SUMMARY=""
while IFS='|' read -r NAME LAYOUT SAY1 SAY2 CLARIFY EXPECT ALLOWED SIMILAR PROTECTED EXCEPTIONS; do
  case "$NAME" in \#*|"") continue;; esac
  C="$U/$NAME"
  step "$NAME"
  cat "$U/$NAME.turns" | cut -c1-400
  P="$(policy "$C")"; CL="$([ -e "$U/$NAME.clarified" ] && echo yes || echo no)"
  echo "  persisted: $P   (expected: enabled=$EXPECT$([ "$EXPECT" = yes ] && echo " exceptions=$EXCEPTIONS"))"
  python3 - "$C/.norma/knowledge.json" <<'EOF'
import json, sys
try:
    for i in json.load(open(sys.argv[1]))["items"]:
        print("    ", i["id"], i["status"], "| guard:", (i.get("guard") or {}).get("paths"), "| narrows:", i.get("narrows"),
              "| scope:", (i.get("scope") or {}).get("paths"), "| staged_check:", i.get("staged_check"), "|", i["statement"][:110])
except OSError:
    print("     nothing stored")
EOF
  if [ "$EXPECT" = yes ]; then
    if echo "$P" | grep -q "enabled=yes" && echo "$P" | grep -q "exceptions=$EXCEPTIONS\$"; then R=success
    elif echo "$P" | grep -q "enabled=yes"; then R="incorrect policy"; else R="not activated"; fi
  else
    if echo "$P" | grep -q "enabled=no"; then R=success; else R="incorrect policy"; fi
  fi
  [ "$R" = success ] && { [ "$CL" = yes ] && R="success after clarification" || R="immediate success"; }
  terminal "$C" 'git add .norma .claude 2>/dev/null; git commit -qm "norma policy" >/dev/null 2>&1; true'
  codes=""
  for f in "$ALLOWED" "$SIMILAR" "$PROTECTED"; do
    terminal "$C" "echo '-- edit' >> '$f' && git add -- '$f'"
    terminal "$C" "$README_BLOCK" > "$U/out" 2>&1
    code="$(sed -n 's/^exit //p' "$U/out" | tail -1)"
    printf '  $ echo "-- edit" >> %s && git add %s && <README check block>   -> exit %s\n' "$f" "$f" "$code"
    sed 's/^/      /' "$U/out" | sed '$d' | head -12
    terminal "$C" "git reset -q -- '$f'; git checkout -q -- '$f' 2>/dev/null || rm -f '$f'"
    codes="$codes $code"
  done
  echo "  outcome: $R; shell exits (allowed, similar, protected):$codes"
  SUMMARY="$SUMMARY
$NAME: $R | clarified: $CL | $P | exits:$codes"
done < "$CASES"

step "Outcomes (expected shell exits: 0 1 1 when enabled; 0 0 0 for the audit control)"
echo "$SUMMARY" | sed '/^$/d; s/^/  /'
