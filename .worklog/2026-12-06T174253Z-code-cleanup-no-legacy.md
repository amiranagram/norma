**Their words:** Yes, do that. Make sure everything is clean, every check passes, and make sure nothing legacy is mentioned, because this is a green field and we do not need any backwards compatibility.

(Sent with a `/remote-control` command.)

**What I did:**
- Removed legacy code: `LEGACY_LEDGER_KEYS` and the ledger upgrade in `note_transcript` and `prune_sessions`; the undo branch that restored exceptions carrying the orphan reason (unreachable now); and the `NORMA_CHILD` guard for an extractor that was never built.
- Kept `orphaned()` and `retire_orphans`. A scratch experiment showed they are live: undoing a rule's record leaves its exception active. I rewrote their tests to build that state through `undo` instead of a hand-made "pre-cascade" store.
- Deleted the ledger-upgrade tests and the lock test that depended on the upgrade write, and switched the remaining lock test to the stale-ledger delete.
- Moved function-local imports to module level, with no import cycles. In `hooks.py` I used `projector.line` to avoid shadowing a loop variable. I left `cli.py`'s lazy dispatch imports alone.
- Fixed every pyflakes finding in the plugin and the tests.
- Wrapped the `PROTOCOL` text and four other overlong lines. Each value was verified identical to the committed one: the `PROTOCOL` text, the cue regexes, `OWN_COMMAND` and `HEADER`. My first wrap attempt changed the `PROTOCOL` text; the equality check caught it, and I rebuilt that block from the committed text.
- Removed the README's development-name line and its "older Claude Code" install path.

Checks: pyflakes clean; tests OK on Python 3.14 and 3.9 (268 tests); compileall ok; plugin and marketplace validate; CLI and hook smoke test ok; `./check` All good; `git diff --check` clean. Not committed.

**Files changed:** plugins/norma/norma/{advisory,cues,enforce,failures,hooks,intent,items,projector,service,staged}.py, README.md, tests/{test_branch_hint,test_guards,test_hold,test_intent,test_lifecycle,test_lock_coordination,test_review_exception,test_secrets,test_staged_readme,test_store_and_projections}.py

**Where it stands:** done, not committed. Still open: the claude.ai `bin/` warning from `claude plugin validate`, and GitHub Actions.
