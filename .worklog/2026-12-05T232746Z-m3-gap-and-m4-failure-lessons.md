## Their words

Continue on dev. Close the M3 lifecycle gap, then implement M4: learning from failure and verified recovery.

Close M3. Reproduce the bug with two live sessions. Session A receives a temporary restriction. The condition becomes true, and session B retires it. On A's next relevant turn, A should receive one correction and complete the formerly restricted action. A fresh session should receive no stale rule or redundant notice. Also verify that undo cannot leave an expired restriction active while its condition still holds. Run the Python 3.9 suite, commit the fix, and fast-forward local main to that verified M3 checkpoint. Continue M4 on dev.

Build M4 around one observable outcome. During ordinary work, a command fails and Claude discovers a working way to accomplish the same project task. In a fresh session, ask only for the task. Claude should choose the verified procedure on its first attempt, in the right part of the project, without being asked to remember anything.

Use ./try-plugin to demonstrate that outcome. Put an unrelated successful command between the failure and the real recovery. Also cover a transient failure resolved by retry and repeated failures with no verified fix. Neither should produce a durable corrective instruction. Record a cause only when the evidence establishes it.

Put a synthetic secret in the failed command's output. Verify that the useful procedure survives while the value and raw output are absent from all plugin-controlled files, including pending observations and backups.

Report the first command actually executed in the fresh session, the exact lesson retained, what the negative cases left on disk, the Python 3.9 results, and the commit IDs. Keep the work log and README current. Stop after M4.

## What I did

- I reproduced the M3 gap with two live sessions (e2e/two-sessions.sh). Session A got no correction, and session B, which never had the rule, got a redundant notice. I fixed it. Each session's ledger now records the rule revisions in its context, and only those sessions get one correction. I also made undo refuse to restore a rule whose end condition still holds. I reran the two-session and lifecycle e2e checks; A got exactly 1 correction and edited the file, and B and fresh C got 0. I committed only the M3 changes from a temporary worktree (104 tests pass on 3.9 there) and fast-forwarded local main to that commit.
- Then I built M4: a failure journal from PostToolUseFailure (metadata only), pairing of a failure with a later verified success for the same task and area, a lesson cue, and evidence attached when Claude records the lesson. I also added unit tests and an ops fixture. The fixture's billing tests only pass from the repo root, and their failure prints a synthetic secret.
- Running e2e/failure-lesson.sh exposed problems, which I fixed one by one: exit codes hidden by `; echo $?`, piped successes counted as verified, Claude declining to record because the user had asked it not to change files, and a heredoc record with a trailing echo being blocked.
- On the final run, the fresh session's first command was `node --test packages/billing/test/*.test.js`. The transient and unresolved cases left no knowledge, only session-ledger metadata. The leak scan found no secret and no raw output.
- I updated the README and the architecture doc. ./check passes, and all 116 tests pass on Python 3.9.

## Files changed

solution/precedent/{service.py,hooks.py,failures.py}, solution/hooks/hooks.json, solution/tests/{test_lifecycle.py,test_failures.py,test_hooks_and_cli.py}, e2e/{drive.py,two-sessions.sh,lifecycle.sh,fixture.sh,failure-lesson.sh}, README.md, docs/architecture.md

## Where it stands

Done; I stopped after M4. Commits: d1860f0 (M3 fix, main is here), 8ed2ec2, 009cf04, 1aebed0, plus this log entry. The README install line still has the OWNER/REPO placeholder until a submission repo exists.
