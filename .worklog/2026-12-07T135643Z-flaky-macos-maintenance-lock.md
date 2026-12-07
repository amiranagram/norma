**Their words:**

[pasted: task brief to fix the flaky macOS CI failure in test_why on commit 01470fb, caused by .git/objects/maintenance.lock appearing in snapshots; asks for a test-only fix passing `-c maintenance.auto=false -c gc.auto=0` in the shared git() fixture helper, repeated test_why runs, full suite on Python 3.9 and 3.14, ./check, a local commit with the work-log entry, and no push; about 12 lines]

**What I did:**

- I read tests/test_why.py and the git() helper in tests/test_staged.py, and confirmed that project(), the merge in RetiredByMerge and the clone in the fresh-clone test all go through git().
- I changed git() to run `git -c maintenance.auto=false -c gc.auto=0 <subcommand>`, so no fixture commit, merge or clone starts detached maintenance. The full snapshots, .git included, are unchanged, and no production code changed.
- I ran `PYTHONPATH=solution:tests python3 -m unittest test_why` 30 times, each test building a fresh fixture: 30 passes, 0 failures.
- I ran the full suite on Python 3.9.25 and 3.14.10 (335 tests, OK on both) and ./check (all good).
- I tested on Linux only (Fedora, git 2.56.1). I did not run on macOS, where the failure was seen, and the flake never reproduced here, so the 30 clean runs do not prove the fix on macOS.
- I left the ResourceWarnings alone, as asked.
- I committed the fix and this entry locally and did not push.

**Files changed:** tests/test_staged.py, and this entry.

**Where it stands:** done locally, not pushed. The macOS CI run after a push is the real confirmation.
