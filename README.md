# Norma

A Claude Code plugin that gives Claude a project memory it can trust. While you work, Norma records the decisions and conventions you state in passing, with who said them, when and why, and the working procedure when a command fails and another one fixes it. It brings each one back only where it applies, replaces outdated lines in `CLAUDE.md` instead of piling on contradicting ones, and retires rules when their condition is met or the code they name has moved.

Norma was called Precedent during development. The git history, the work log (`.worklog/`) and saved evaluation results and logs keep that name, because they record what happened at the time.

## Install

```
/plugin install norma --marketplace amiranagram/norma
```

With an older Claude Code, use `/plugin marketplace add amiranagram/norma`, then `/plugin install norma@norma`. To try it from a clone: `claude --plugin-dir ./solution`.

To update: `claude plugin marketplace update norma`, then `claude plugin update norma@norma`, and start a new Claude session. Claude Code installs a new version only when the plugin's version number changes.

**Requirements:** macOS or Linux, `python3` 3.9 or newer (standard library only, no packages to install), and Claude Code. `git` is optional; without it, branch conditions and rename detection are unavailable and such rules go to review. If `python3` is missing or too old, the plugin says so once at session start and otherwise stays out of the way.

## What works today

| Job | What Norma does |
|---|---|
| Remember what was agreed, and why | When you state a decision, convention, constraint or temporary restriction, Claude records it with `norma record`: the statement, the reason, who said it (`user`, or the person you name, such as "Sara decided…") and the date. A hook flags messages that look like such knowledge (including team procedures such as "we run migrations with scripts/migrate.sh"), and Claude is reminded once if it neither records nor dismisses them. `norma record` runs as a Bash call of its own; a leading `cd` to the project root is fine, and any other command chained to it is turned away with that instruction. If you say "don't remember this" or ask for no file writes, Norma keeps nothing from that request and holds `norma record`; asking to leave the code untouched does not stop recording. |
| Apply a rule only where it belongs | Rules scoped to paths become `.claude/rules/norma/*.md` files with `paths:` frontmatter, which Claude Code loads natively when those files are touched. Before Claude creates a new file in such an area, the rule is delivered once. Task rules (triggers, aliases, exclusions such as "release" but not "release notes") are injected when a matching request arrives. Command rules are delivered before a matching command runs. An area rule ("billing hooks go in `packages/billing/src/hooks/`") reaches a request that names both its area and its subject, and nothing else. |
| Keep the instructions clean | Before adding a rule, Norma compares it with existing rules and with the lines people wrote in `CLAUDE.md` files. A replacement rewrites the outdated line in place. An exception keeps the broader line and adds a scoped exception. Similar wording never becomes a duplicate. `norma undo` reverts a change line by line and keeps unrelated edits made since. |
| Learn from a failure and its fix | When a command fails and a different command then succeeds for the same task in the same part of the project (even with other work in between), Claude is asked once to judge it and, if it is how the project works, records the working procedure with `"speaker": "observed"`. The failed and working command lines are kept as evidence; the failure output never is. A cause is recorded only when the failure output showed it. A success counts only from the real exit status of the step itself: a pipe or a background job never proves a fix, a `cmd; echo "exit=$?"` run counts only when the marker can only be the shell's own last line (or Claude Code's metadata reports a hidden failure), and output that merely looks like a marker leaves the result unknown. The same command succeeding on retry is treated as transient and teaches nothing; failures with no verified fix stay as session-local metadata and never become rules. A command line that contains a secret is replaced by a placeholder. |
| Know when a rule stops applying | Temporary rules end on their own: after a date, when a branch is merged, when a path appears or disappears, or when you say so. Every session that had the rule in context is told once that it ended or changed, whichever session caused it; a session that never had it is told nothing. Exceptions to a rule end with it. Undo will not bring back a rule whose end condition still holds. Deleting an unmerged branch does not end the rule. When a file a rule names is moved, the reference is updated if the move is certain (git rename or identical content). If the move is ambiguous or the file is gone, the rule goes to review and is not applied until you confirm it. A rule forbidding a file stays while that file is absent. |
| Stop a rule being broken twice | A rule you stated (or a lesson you confirmed) can carry a guard: commands it forbids (`scripts/stamp.sh`, matched however it is run: `sh`, `./`, after a `cd`, inside `bash -c`) or files it protects (edits, redirections, `tee`, `sed -i`, `cp`, `mv`, `rm`). The first breach runs, and Claude gets the rule and the alternative with the result. The second distinct breach, even in another session, is denied before it runs (a `PreToolUse` deny with the rule, the reason, who set it and the permitted alternative), and the rule is revised to blocking. Say "block this from now on" and it blocks from the first attempt. Exceptions you state ("dry runs are fine") are let through, and retiring the rule lifts the block at once. Repeated hook events, the same command again in one request and first-write context delivery never count as attempts. Lessons Norma observed stay advisory: they never block unless you confirm them. Bash detection is best effort; edit tools are matched exactly. |
| Never keep a secret | Every byte Norma writes is checked first against the values in your `.env*` files, secret-named environment variables and known token formats. A match is refused before anything reaches disk, and the error names the field, never the value. At each session start, a sweep removes anything that has since become a known secret from every copy Norma controls. |

Useful commands, which Claude runs for you as well: `norma status`, `norma undo [id]`, `norma forget <id>`, `norma end <id>`, `norma confirm <id>`, `norma enforce <id>`, `norma enable-check <id>`, `norma disable-check <id>`, `norma reconcile [--force]`, `norma repair`.

## When a procedure keeps failing

If the same project command fails twice for the same task and area (in one session or across sessions), and no fix has been seen, Norma keeps one **advisory**. The next time Claude is about to run that command, in any session, it is told once, before the run: what failed, where, how often (exit codes, sessions, dates), that no replacement is verified, and a next step based on what was seen (for example "an import could not be resolved: check where and how the project says to run it", with the files in your project that describe how it runs things). Unrelated work never hears about it.

Only real failures count: a known non-zero exit of the task step itself, or the test runner's own verdict. Denied or interrupted commands, ambiguous outcomes, network and timeout errors, and machine-specific failures (command not found, permission denied, killed) do not. Two reports of one run count once. A procedure is the program with its own task arguments, in its area: `npm --prefix packages/billing test` and `cd packages/billing && npm test` are one procedure; `npm run test:unit` and `npm run test:integration` in the same package are two, and one script working never retires or replaces the other's advisory. Output is read to tell these apart and then dropped: Norma keeps the command (never one containing a secret), its exit codes and a cause label.

An advisory is evidence, not a rule: it has no guard, cannot be enforced, confirmed or checked on commits, and is never written to a rule file. If the same command later works, Norma retires it. If a different command works for the same task, Norma offers that as a lesson, and recording the lesson replaces the advisory. `norma forget <id>` dismisses it for good. `norma status` lists it. The one-time hold is not a guard breach: it counts no violation, and re-issuing the same command in that session runs it. Under a write hold ("don't change any files") the advisory is told without holding the command.

## Check a commit outside Claude

A rule that protects files can also be checked against commits you make yourself, from any terminal, with Claude closed. Example: you tell Claude "Freeze changes under migrations/legacy/ until the migration branch merges. The README is an exception." Claude records the rule (with `"guard": {"paths": ["migrations/legacy/**"]}` and the branch condition) and the README exception.

1. **Enable it, explicitly.** Ask Claude to check it on commits, or run `norma enable-check <id>` yourself (`norma status` shows the id). Only a rule you stated that protects files or directories qualifies; reminders, observed lessons and command restrictions are refused. `norma disable-check <id>` turns it off.
2. **Stage or commit the policy.** The check reads `.norma/knowledge.json` from the index, never from the working tree, so enabling has no effect until you run `git add .norma/knowledge.json`, and an unstaged edit to it cannot change a verdict. The staged policy is the authority: a commit that changes a rule together with the files it affects (lifting a freeze, adding an exception) is judged by the rule as staged in that commit, and the check notes that the commit changes the policy, so a reviewer sees it.
3. **Run the check once by hand.** Use the Norma that Claude Code runs for this project: `claude plugin list --json` names it (`installPath`, or `readFromFolder` for a plugin installed from a local folder). Its `enabled` describes the directory you run it in and is repeated on every entry, other projects' installs included, so the lookup runs from the repository root and keeps only the `norma@norma` install for all your projects or for this one:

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

It should print a `norma:` line and `exit 0` (nothing breaks an enabled rule; also when no policy is staged or no rule is enabled, which it says) or `exit 1` (a violation, explained with the staged path, the rule, its reason and its end condition). `exit 2` means the check could not run: not a git repository, or a staged policy that is unreadable or invalid. If no install applies, or two installs of different versions do (say, one for all projects and an older one for this project), the lookup names them and stops with `exit 2` without running anything. From a clone of this repository, `<clone>/solution/bin/norma check --staged` works too.

4. **Then, if you like, run it on every commit.** This makes it the pre-commit hook; a hook you already have is kept as `pre-commit.before-norma` and still runs first. The hook looks Norma up at each commit, so it follows plugin updates:

```
HOOK="$(git rev-parse --git-path hooks)/pre-commit"
if [ -e "$HOOK" ] && ! grep -q 'check --staged' "$HOOK"; then
  if [ -e "$HOOK.before-norma" ]; then echo "stopped: $HOOK.before-norma already exists"; else mv "$HOOK" "$HOOK.before-norma"; fi
fi
if [ ! -e "$HOOK" ]; then
  mkdir -p "$(dirname "$HOOK")"
  cat > "$HOOK" <<'HOOK_EOF'
#!/bin/sh
# Norma's staged check (README: "Check a commit outside Claude"). A hook that was here before runs first.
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

The staged paths are compared with `HEAD` (with nothing, on a first commit): additions, modifications, deletions, and renames into or out of a protected area. An exception's paths pass. The rule's end condition is evaluated on the spot, so once the migration branch is merged the same commit passes even if Claude has not run since. The check writes nothing: not the index, the working tree or Norma's state.

## What gets written where

| Path | Committed? | What it holds |
|---|---|---|
| `.norma/knowledge.json` | yes, if you commit it | The canonical store: each rule's statement, reason, who said it and when, scope, conditions, watched files (path plus a short content hash), status and revision history. It holds only references to evidence, never raw text. |
| `.claude/rules/norma/*.md` | yes, if you commit it | Generated from the store. Each file carries a hash header, so hand edits are detected and kept, never overwritten. |
| `CLAUDE.md` (any level) | yours | Changed only when a rule explicitly replaces one of its lines: one line, in place. Code blocks, comments and tag blocks such as `<work-log>` are never touched. |
| `.norma/local/` | no (its own `.gitignore`) | A lock, the last good copy of the store, per-session ledgers (cue ids, which rule revisions are in the session's context, failed task commands with exit codes awaiting a fix, the session transcript's path, and for a pending replace-or-exception decision the id of the prompt that raised it; never prompt text, word hashes or command output), the undo log, and `attempts.json` (per rule: a count and short hashes of the attempts, never the command). Session ledgers are pruned after 7 days. |

Nothing else is written. Prompts, transcripts, command output and secret values are never stored.

**Privacy.** Norma stores the project rules it selects: the statement, reason, who said it and when, and where it applies. It does not store what you type. To decide whether a rule is a new exception or a replacement, it can read the relevant turns of the current session's transcript (from the turn that raised the decision onward) at that moment, and keeps nothing from them. Turns where you said "don't remember this" or "no file writes" are skipped. Earlier development builds kept salted per-word fingerprints of prompts in session ledgers; this version no longer stores them, and it removes any left over at the next session start or ordinary prompt.

## Network

None. Norma makes no network requests and no model calls of its own: the Claude session you are already running does the understanding. Its only external program is local `git`, used read-only (`rev-parse`, `ls-files`, `diff`, `merge-base`, `symbolic-ref`). It never fetches, pulls, pushes or commits. The manifest declares an empty `network.hosts` list.

## How it works

Hooks (`SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PostToolUse`, `PostToolUseFailure`, `InstructionsLoaded` and `Stop`) call the `norma` command in `solution/bin`. Every hook fails open, so Norma can never block your work by crashing. Design notes are in `docs/architecture.md` and decisions in `docs/adr/`.

## Development

```
cd solution && python3 -m unittest discover -s tests      # unit and integration tests
e2e/lifecycle.sh haiku                                     # end-to-end checks through ./try-plugin (real Claude)
```

The other end-to-end checks are `e2e/advisory.sh`, `upgrade-staged.sh`, `staged-check.sh`, `capture-staged.sh`, `guard.sh`, `guard-ordinary.sh`, `failure-lesson.sh`, `decline.sh`, `two-sessions.sh`, `cross-session.sh`, `task-recall.sh`, `command-recall.sh`, `area-placement.sh`, `claude-md.sh` and `sweep-check.sh`.

## Evaluation

`python3 eval/run.py <run>` runs a held-out evaluation of the six jobs on a fixture unlike the development ones, with three trials per scenario in fresh, independent sessions, a plugin arm through `./try-plugin` and a no-plugin baseline from the same project state. The fixture, prompts and pass criteria were frozen before the first run (`eval/SPEC.md`). Every outcome is kept in `eval/results/`; `eval/RESULTS.md` reports them before and after fixes. A second, time-boxed pass (M6.1: corrected checkers, a frozen fresh variation, two failure-learning fixtures) is reported in `eval/RESULTS-M6.1.md`.

### Release candidate 0.3.1 (M8 staged check + M9 advisories)

Run on the candidate commit `371b16f` (`solution/` tree `05ed34b`) with Claude Code 2.1.337 and haiku; logs in `eval/results/rc-0.3/`.

| Check | Result |
|---|---|
| Python 3.9 suite, `./check` | 272 tests OK; All good |
| Clean consumer, upgrade from the published 7400703 (0.1.0) with the README's commands | updated to 0.3.1; installed files identical to `solution/` at the candidate; a fresh Claude session and the README's terminal lookup both resolve the 0.3.1 install |
| Staged check, learned in plain words (`e2e/upgrade-staged.sh`) | rule and README exception captured and enabled without clarification; terminal check: exception exit 0, protected edit exit 1, after the branch merges exit 0 |
| Staged check, demo (`e2e/staged-check.sh`) | 0, 0, 1, 1, 1, 1, 1, 0 as expected; state unchanged by repeated checks |
| Guard (`e2e/guard.sh`) | first breach runs with a reminder; first-write delivery counts nothing; second breach denied in a fresh session; exception passes; forgetting lifts the block; "block this from now on" blocks the first attempt |
| Advisory (`e2e/advisory.sh`) | two failing sessions → one advisory; unrelated session told nothing; fresh session held once before its retry, unchanged retry ran, recovery recorded and replaced the advisory; the next two sessions ran the recovery first and were told nothing; no leak |

The first candidate, 0.3.0 (`e6663f3`), failed two of these: the advisory was not delivered to a retry chained after other commands, and in the plain-words staged-check run Claude undid a guard-less rule to add a guard, dropping its exception, so nothing was enabled. Both were fixed in `f42ec1f`; those logs are kept in `eval/results/rc-0.3/0.3.0-e6663f3/`.

## License

MIT for the original Norma code; see `LICENSE`. Files from Proxify's challenge starter kit (`check`, `try-plugin`, the work-log setup) keep their original terms.
