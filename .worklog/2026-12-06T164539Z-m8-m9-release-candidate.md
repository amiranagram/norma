# M8+M9 release candidate

**Their words:**

[pasted: M9 accepted; freeze scope and prepare the combined M8+M9 release candidate: verify procedure identity with two test scripts in one package, verify the advisory hold leaves violation counters unchanged and an unchanged retry proceeds, integrate m9 with dev in a clean worktree keeping the other session's work-log entries, give the candidate a fresh plugin version and verify from a clean consumer that hooks and the ordinary-shell staged checker load it, run the Python 3.9 suite, ./check and the live guard, staged-check and advisory scenarios on the exact candidate, update README and work log, report SHA, version, installed revision and failed attempts; leave the public push and video; about 20 lines]

**What I did:**

- In the m9 worktree I wrote a test for procedure identity. It failed: one failure each of `npm run test:unit` and `npm run test:integration` made a two-failure advisory. I keyed procedures by the program and the task step's own arguments (dropping flags, `run` and a path that only names the package), and required the same particular task for a recovery. The `--prefix`/`cd` positive case still passes.
- I added a test that the advisory hold leaves attempts.json and the store unchanged and that an unchanged retry runs; it passed without changes. I added a test for a held turn ("don't change any files"); it failed, because the hold repeated on every retry. Now the advisory is told as context and the command runs (`7e31b44`).
- I extended e2e/upgrade-staged.sh to compare the installed files with the candidate's solution/ tree, and bumped the plugin to 0.3.0 (`c1100bf`, `e6663f3`).
- The live runs on 0.3.0 found two failures. A retry chained after other commands was not held. In the plain-words staged-check run, Claude undid a guard-less freeze to add a guard and lost the exception, so nothing was enabled. I fixed both: every task step is checked, and the enable-check refusal now explains how to re-record with supersedes. I also narrowed the advisory leak check to Norma's own failure records (a lesson's rationale may name ENOENT) (`f42ec1f`). Then I bumped to 0.3.1 (`371b16f`).
- On 371b16f: Python 3.9 suite 272 OK, ./check All good, and guard, upgrade/staged-check, staged-check demo and advisory scenarios all as expected (haiku). Installed 0.3.1 was identical to solution/ tree 05ed34b. I wrote the README results and saved the logs with home paths removed (`9df931e`).
- I fast-forwarded dev to this commit after writing this entry; the other session's four work-log entries and the demo files in the main checkout were left as they were.

**Files changed:**

solution/norma/advisory.py, solution/norma/service.py, solution/norma/hooks.py, solution/norma/staged.py, solution/.claude-plugin/plugin.json, solution/tests/test_advisory.py, solution/tests/test_policy_capture.py, e2e/advisory.sh, e2e/upgrade-staged.sh, README.md, eval/results/rc-0.3/ (8 logs), this entry.

**Where it stands:**

Done: release candidate 0.3.1 is on dev, not pushed. The public push and the submission video are left for hand-in.
