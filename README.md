# Norma

Norma is a Claude Code plugin that remembers what your project has decided, so you never have to say it twice. When you state a decision, convention or temporary restriction, Claude records it with who said it, when and why. Norma brings each rule back only where it applies, replaces outdated `CLAUDE.md` lines instead of piling on contradicting ones, learns the working procedure when a failing command gets fixed, and retires a rule when its end condition is met or the code it names moves.

## Requirements

- macOS or Linux, and Claude Code.
- Python 3.9 or newer as `python3`. Norma uses only the standard library, so there is nothing to install.
- `git` is optional. Without it, branch conditions and rename tracking are unavailable, and rules that need them go to review.

If `python3` is missing or too old, Norma says so once at session start and stays out of the way.

## Installation

```
claude plugin marketplace add amiranagram/norma
claude plugin install norma@norma
```

To update, then start a new session (Claude Code installs a new version only when the version number changes):

```
claude plugin marketplace update norma
claude plugin update norma@norma
```

To remove it: `claude plugin uninstall norma@norma`.

## Usage

Work as usual. When you state something durable, such as "we use pnpm, never npm", "Sara decided responses are wrapped in `data`" or "freeze migrations/legacy/ until the migration branch merges", Claude records it with `norma record`. A hook flags messages that look like project knowledge, and Claude is reminded once if it neither records nor dismisses them. Say "don't remember this" and nothing from that request is kept.

What Norma does with a rule:

- **Delivers it where it applies.** Path rules become `.claude/rules/norma/*.md` files that Claude Code loads when matching files are touched. Task and command rules are injected when a matching request or command arrives.
- **Keeps `CLAUDE.md` clean.** A rule that replaces a `CLAUDE.md` line rewrites that line in place. An exception keeps the line and adds a scoped exception. Similar wording never becomes a duplicate.
- **Learns from failures.** When a command fails and a different one then works for the same task, Claude is asked whether that is how the project works, and records the procedure if so. A command that keeps failing with no known fix becomes an advisory that Claude hears once before running it again.
- **Retires it.** A rule can end after a date, when a branch merges, when a path appears or disappears, or when you say so. When a file it names moves, the rule follows; when the move is uncertain, the rule waits for your review.
- **Enforces it.** A rule that forbids a command or protects files reminds Claude on the first breach and blocks the second, in any session. Say "block this from now on" to block from the first attempt. Procedures Norma observed never block unless you confirm them.

Claude runs the `norma` command for you; you can run it too:

| Command | What it does |
|---|---|
| `norma status` | List what Norma knows, with ids |
| `norma why <id>` | Explain one rule: who set it and why, where it applies, its status, what ends it or ended it |
| `norma undo [id]` | Revert this session's last change, or the latest change to one rule |
| `norma forget <id>` | Retire a rule |
| `norma end <id>` | End a temporary rule because its condition is met |
| `norma confirm <id>` | Keep a rule that needs review, as written |
| `norma enforce <id>` | Block breaches of a guarded rule from the first attempt |
| `norma enable-check <id>`, `norma disable-check <id>` | Check commits against a file rule, or stop |
| `norma reconcile [--force]` | Regenerate the rule files from the store |
| `norma repair` | Restore the store from its last good copy |

An id in a reminder, a block or a retirement notice can be pasted into `norma why`. It only reads the committed `.norma/knowledge.json`, so it works in a fresh clone with Claude closed:

```console
$ norma why k-1265af
k-1265af  constraint, retired
  Freeze changes under migrations/legacy/ until the migration branch merges.

  Why:          The migration branch rewrites these files; edits here would conflict.
  From:         Sara (relayed by the user), 2026-12-07, stated in conversation (at commit 7706df7e52f3)
  Applies to:   files matching migrations/legacy/**
  Guard:        not enforced now; while in force it reminds Claude on the first breach and blocks the next one: migrations/legacy/**
  Was to end:   when branch migration is merged into main
  Status:       retired on 2026-12-07
  Ended by:     branch migration was merged into main
  Exceptions:   k-a6ab1c [retired] The README under migrations/legacy/ may still be edited. (in migrations/legacy/README.md)
  History:      rev 1 2026-12-07: created
                rev 2 2026-12-07: retired: ended: branch migration was merged into main
```

## Checking commits

A rule that protects files can also be checked on commits you make outside Claude. Say you told Claude "Freeze migrations/legacy/ until the migration branch merges; its README is the exception."

1. Enable the check: ask Claude, or run `norma enable-check <id>`. Only a rule you stated that protects files qualifies.
2. Stage the policy with `git add .norma/knowledge.json`. The check reads the staged store, never the working tree, so a commit that changes a rule is judged by the rule as staged in it.
3. Run it once. This finds the Norma install that Claude Code uses for this project and runs its check:

```
cd "$(git rev-parse --show-toplevel)"
NORMA="$(claude plugin list --json | python3 -c 'import json, os, sys
here = os.path.realpath(".")  # norma@norma installs for all your projects (no projectPath) or for this one
found = {p.get("readFromFolder") or p.get("installPath") for p in json.load(sys.stdin)
         if p.get("id") == "norma@norma" and p.get("enabled")
         and os.path.realpath(p.get("projectPath") or here) == here}
if len(found) != 1 or None in found:
    sys.exit(print("norma: " + ("more than one norma@norma install applies to " + here + ": " + ", ".join(map(str, found))
                                if found else "no enabled norma@norma install applies to " + here)
                   + " (see claude plugin list)", file=sys.stderr) or 2)
print(found.pop() + "/bin/norma")')" && "$NORMA" check --staged; echo "exit $?"
```

`exit 0` means nothing breaks an enabled rule. `exit 1` names the staged path, the rule, its reason and its end condition. `exit 2` means the check could not run: not a git repository, an invalid staged policy, or no single matching install.

4. Optionally, make it your pre-commit hook. A hook you already have is kept as `pre-commit.before-norma` and runs first:

```
HOOK="$(git rev-parse --git-path hooks)/pre-commit"
if [ -e "$HOOK" ] && ! grep -q 'check --staged' "$HOOK"; then
  if [ -e "$HOOK.before-norma" ]; then echo "stopped: $HOOK.before-norma already exists"; else mv "$HOOK" "$HOOK.before-norma"; fi
fi
if [ ! -e "$HOOK" ]; then
  mkdir -p "$(dirname "$HOOK")"
  cat > "$HOOK" <<'HOOK_EOF'
#!/bin/sh
# Norma's staged check (README: "Checking commits"). A hook that was here before runs first.
if [ -x "$0.before-norma" ]; then "$0.before-norma" "$@" || exit $?; fi
cd "$(git rev-parse --show-toplevel)" || exit 2
NORMA="$(claude plugin list --json 2>/dev/null | python3 -c 'import json, os, sys
here = os.path.realpath(".")  # norma@norma installs for all your projects (no projectPath) or for this one
found = {p.get("readFromFolder") or p.get("installPath") for p in json.load(sys.stdin)
         if p.get("id") == "norma@norma" and p.get("enabled")
         and os.path.realpath(p.get("projectPath") or here) == here}
if len(found) != 1 or None in found:
    sys.exit(print("norma: " + ("more than one norma@norma install applies to " + here + ": " + ", ".join(map(str, found))
                                if found else "no enabled norma@norma install applies to " + here)
                   + " (see claude plugin list)", file=sys.stderr) or 2)
print(found.pop() + "/bin/norma")')"
[ -n "$NORMA" ] || { echo "norma: commit not checked (git commit --no-verify skips this check)" >&2; exit 2; }
exec "$NORMA" check --staged
HOOK_EOF
  chmod +x "$HOOK"
fi
```

The check compares staged paths with `HEAD`, lets exceptions through, evaluates end conditions on the spot and writes nothing.

## Data and privacy

| Path | Commit it? | What it holds |
|---|---|---|
| `.norma/knowledge.json` | yes | The store: each rule's statement, reason, who said it and when, scope, conditions and history |
| `.claude/rules/norma/*.md` | yes | Rule files generated from the store; hand edits are detected and kept |
| `.norma/local/` | no, it ignores itself | A lock, a backup, the undo log and session metadata (pruned after 7 days) |

Norma changes a `CLAUDE.md` file only when a rule replaces one of its lines: that one line, in place. Afterwards it changes only the lines it wrote: it removes one when its rule ends, renames a file in it when that file moves, and takes it out while the rule awaits review (`norma confirm` puts it back). A line you edited is left as you wrote it, and Norma tells you. An edit interrupted mid-way is finished at the next session start.

- Norma stores rules, never prompts, transcripts or command output. To tell an exception from a replacement, it reads the relevant turns of the current transcript at that moment and keeps nothing from them.
- Every write is checked against the values in your `.env*` files, secret-named environment variables and known token formats. A match is refused before it reaches disk.
- Norma makes no network requests and no model calls of its own. Its only external program is local `git`, used read-only.

## Contributing

Norma is Python 3.9 with the standard library only. Hooks in `solution/hooks/` call `solution/bin/norma`, and every hook fails open. [`AGENTS.md`](AGENTS.md) holds the conventions and [`adrs/`](adrs/README.md) the design decisions.

```
PYTHONPATH=solution python3 -m unittest discover -s tests
claude plugin validate solution
```

## License

MIT; see [`LICENSE`](LICENSE). `check`, `try-plugin` and the work-log setup come from Proxify's challenge starter kit and keep their original terms.
