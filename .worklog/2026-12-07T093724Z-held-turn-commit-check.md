# Held turn: enable-check and disable-check

**Their words:**
[pasted: task brief, about 9 lines — start from local master at d76cf18; check whether a "Don't change any files" turn still approves `norma enable-check <id>` and `norma disable-check <id>` (seen on published 6fb2618, each changed knowledge.json); reproduce through the real prompt and PreToolUse hooks in a disposable project, fix it if present, test enabling a disabled rule and disabling an enabled one on a held turn (denied, Norma's project files byte-for-byte unchanged) and on an ordinary turn (still work), keep `why`, `status` and `check --staged` usable during a hold, check every state-changing CLI command is covered, use the existing tests, run the full suite and ./check, commit locally, report in chat, leave the demo and submission layout alone, stop before pushing]

**What I did:**
- I reproduced it on d76cf18 with a scratch script that drove the real `norma hook` binary in a disposable project: on a held turn both commands were approved, and running them changed knowledge.json.
- Cause: the held-turn check in `hooks.py` used a denylist (`MUTATING`) that left out enable-check and disable-check. It also looked only at the first `norma` call, so a changing call placed after a read-only call's heredoc (`norma status <<'EOF' … EOF` then `norma forget k-…`) got through.
- Fix: replaced the denylist with an allowlist of read-only commands (`status`, `why`, `check`), so any new command is held unless it is added there. The check now covers every `norma` call in the command. I also updated the no-writes notice to say which commands still run.
- I added `HeldCommitCheck` to `tests/test_hold.py`, which runs through the real binary. It covers: enable on a disabled rule and disable on an enabled rule are denied on a held turn, and the whole project is byte-for-byte unchanged; both still work on an ordinary turn; status, why and check --staged are approved and run on a held turn without changing anything; every command the CLI dispatches (read from cli.py) is one the hook judges, and every changing one is denied on both hold kinds, alone and after a heredoc.
- I ran the new tests against the old hook and they failed (26 failures). With the fix: full suite 306 OK, ./check all PASS. I committed locally as 245ebba and did not push.

**Files changed:** plugins/norma/norma/hooks.py, tests/test_hold.py, .worklog/2026-12-07T093724Z-held-turn-commit-check.md

**Where it stands:** Done and committed locally, not pushed (as asked). The demo and submission layout were not touched. The worklog entry is not committed.
