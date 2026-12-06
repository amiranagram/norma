#!/bin/sh
# M8: `norma check --staged` from a normal terminal, with Claude closed, as the README describes it.
# The rule: "Freeze changes under migrations/legacy/ until the migration branch merges. The README is an
# exception." It is set up with the same `norma record` calls Claude makes when you say that (so the run
# is deterministic), then enabled as a staged check by the user. Every command below is printed with its
# output and exit status. Run it with a clean environment to be sure nothing of Claude's is involved:
#   env -i HOME="$HOME" PATH=/usr/bin:/bin sh e2e/staged-check.sh
HERE="$(cd "$(dirname "$0")" && pwd)"; REPO="$(cd "$HERE/.." && pwd)"
P=/tmp/norma-demo-staged
case "$P" in /tmp/norma-demo-*) rm -rf "$P" "$P.bin";; esac
mkdir -p "$P" "$P.bin"
export GIT_AUTHOR_NAME=dev GIT_AUTHOR_EMAIL=dev@example.invalid GIT_COMMITTER_NAME=dev GIT_COMMITTER_EMAIL=dev@example.invalid
run() { printf '$ %s\n' "$*"; sh -c "$*" 2>&1 | sed 's/^/  /'; }
check() { printf '$ norma check --staged\n'; norma check --staged > "$P.out" 2>&1; code=$?; sed 's/^/  /' "$P.out"; echo "  [exit $code]"; }
state() { (cd "$P" && { sha1sum .git/index; git ls-files -s; git diff; git status --porcelain --untracked-files=all;
  find .norma .claude -type f -exec sha1sum {} \; | sort; ls -la --time-style=+%s .norma .norma/local 2>/dev/null; } | sha1sum | cut -c1-12); }

echo "## Install (README: link the command once). Here the link points at this clone and goes in a demo bin dir."
run "ln -s '$REPO/solution/bin/norma' '$P.bin/norma'"
PATH="$P.bin:$PATH"; export PATH
cd "$P" || exit 1
run "git init -q -b main && mkdir -p migrations/legacy app && echo 'create table orders (id int);' > migrations/legacy/0001_orders.sql && echo '# Legacy migrations' > migrations/legacy/README.md && echo 'x = 1' > app/models.py && git add -A && git commit -qm init"
run "git checkout -qb migration && mkdir -p migrations/v2 && echo 'create table orders (id bigint);' > migrations/v2/0001_orders.sql && git add -A && git commit -qm 'rewrite migrations' && git checkout -q main"

echo; echo "## The rule and its exception, recorded as Claude records them"
cat > "$P.rule.json" <<'EOF'
{"kind": "constraint", "speaker": "user", "statement": "Freeze changes under migrations/legacy/ until the migration branch merges.", "rationale": "The migration branch rewrites these files; edits here would conflict with it.", "scope": {"paths": ["migrations/legacy/**"]}, "guard": {"paths": ["migrations/legacy/**"]}, "conditions": [{"type": "branch_merged", "branch": "migration"}], "resolution": {"new": true}}
EOF
K=$(norma record < "$P.rule.json" | sed -n 's/.*"item": "\(k-[0-9a-f]*\)".*/\1/p')
printf '{"kind": "constraint", "speaker": "user", "statement": "The README in migrations/legacy/ may still be edited.", "scope": {"paths": ["migrations/legacy/README.md"]}, "resolution": {"narrows": "%s"}}' "$K" > "$P.exc.json"
X=$(norma record < "$P.exc.json" | sed -n 's/.*"item": "\(k-[0-9a-f]*\)".*/\1/p')
echo "  recorded $K (the freeze) and $X (the README exception)"

echo; echo "## Enable it as a staged check (explicit), then stage and commit the policy"
run "norma enable-check $K"
run "git add .norma/knowledge.json .claude && git commit -qm 'norma: freeze migrations/legacy' && git log --oneline | head -1"

echo; echo "## 1. The README exception passes"
run "echo 'Frozen until the v2 migrations land.' >> migrations/legacy/README.md && git add migrations/legacy/README.md"
check
run "git commit -qm 'readme note' && git log --oneline | head -1"

echo; echo "## 2. An unstaged protected edit is ignored"
run "echo '-- local experiment' >> migrations/legacy/0001_orders.sql"
check

echo; echo "## 3. The same edit, staged, fails"
run "git add migrations/legacy/0001_orders.sql"
check

echo; echo "## 4. An unstaged policy edit cannot change the verdict (the rule disabled in the working tree only)"
run "norma disable-check $K >/dev/null && git status --short"
check
run "git checkout -- .norma .claude && git status --short"

echo; echo "## 5. Same from a subdirectory, run three more times: index, working tree and Norma state unchanged"
before=$(state)
printf '$ (cd migrations/legacy && norma check --staged) x3\n'
for i in 1 2 3; do (cd migrations/legacy && norma check --staged >/dev/null 2>&1; echo "  [exit $?]"); done
after=$(state)
echo "  state fingerprint before $before, after $after: $([ "$before" = "$after" ] && echo unchanged || echo CHANGED)"

echo; echo "## 6. The migration branch merges (Claude still closed); the same staged edit now passes"
run "git restore --staged migrations/legacy/0001_orders.sql && git merge -q --no-ff -m 'merge migration' migration && git add migrations/legacy/0001_orders.sql"
check
run "norma status | grep $K"
echo "  (the stored rule still reads active: the check wrote nothing; the merge was evaluated in memory)"
run "git commit -qm 'legacy: local experiment' && git log --oneline | head -1"
