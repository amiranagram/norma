# M7 consistency pass

## Their words

[pasted: keep "don't change any files" as a complete write hold; keep both undo fixes; append-only commits on dev. One bounded consistency pass before the staged-check extension, from docs/review-m7.md: (1) repair interrupted CLAUDE.md updates (replacement and forget), finish or recognise the edit, keep a human edit and surface it once, idempotent, undo still works; (2) keep an exception attached to its parent while the parent needs review, in instructions, hooks and enforcement, resuming after confirmation; (3) coordinate session pruning with concurrent writes through the lock, check each caller, deterministic test; (4) validate the pytest/unittest `| tail` change against real runner output, tell a runner verdict from a process exit, cover pass, zero tests, failure and a standalone "OK"; version the evaluator's zero-test correction and keep the frozen scores visible. Run the 3.9 suite, ./check and the affected live scenarios; report each reproduced failure, before and after, commit IDs; stop after this pass. About 15 lines]

## What I did

- (1) I reproduced both interruptions (tests and e2e/md-interrupt-repro.py), then added a flag and a settled mark to undo entries that edit CLAUDE.md. Reconciliation and undo now finish, recognise, or keep-and-report the edit. 10 new tests. Commit 57fea7f.
- (2) I reproduced the lone exception: 4 tests failed on the old code. I added `items.suspended` and one predicate, `items.in_force`, used by delivery, rule files and enforcement; `norma status` lists the waiting exception. Commit b4cefae.
- (3) I checked every writer's lock use. Two wrote outside the lock: `prune_sessions` and the first-use `.gitignore` in `locked()`. A deterministic interleaving (pause inside the write, another session reconciles) reproduced `FileNotFoundError` for both. Both are now under the lock; 3 tests, including one asserting every write in a whole session holds the lock. Commit a2a598f.
- (4) I installed pytest from PyPI into scratch venvs and captured 90 real `| tail` runs (Python 3.9 and 3.14, pytest 8 and 9). On that output fc21503 called a Python 3.9 zero-test run ("Ran 0 tests … OK"), an all-skipped run and a lone "OK" successes, and missed `pytest -q`. I rewrote the verdict reader against the captured runs; a verdict now returns no exit code. Of 2,076 recorded calls replayed, 1 is classified differently. Commit 83fa994.
- (4b) Checker v2.3 counts zero-test runs as not succeeding; v2.2 is still callable. eval/results/rescore-v2.3.md shows recorded, v2.2 and v2.3 scores: no pass/fail changes. Commit e9bb2e6.
- Python 3.9 suite: 208 tests OK. ./check: All good. Live, on haiku: claude-md, exception, orphan, lifecycle and two-sessions as expected. failure-lesson run 1 offered no lesson: Claude ran the recovery inside a multi-step call, which both versions classify the same (replayed). Run 2 offered, stored and delivered the lesson. J4T2: 1/3, with the two failures unverifiable as before. Docs and logs: commit 4fd99be.
- I did not touch the demo files, the published repo or earlier history; nothing was pushed.

## Files changed

- solution/norma/service.py, hooks.py, items.py, projector.py, enforce.py, store.py, failures.py
- solution/tests/test_md_repair.py, test_review_exception.py, test_lock_coordination.py (new), test_failures.py, tests/fixtures/runner_tails.json (new)
- e2e/md-interrupt-repro.py, e2e/lock-race-repro.py (new)
- eval/checks_v2.py, eval/test_checks.py, eval/rescore_v23.py (new), eval/results/rescore-v2.3.md, eval/results/m7c-e2e/, eval/results/m7c-candidate/
- docs/review-m7.md
- this entry

## Where it stands

Pass done; stopped as asked, before the staged-check extension. Nothing pushed; public master is still 7400703.
