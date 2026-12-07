**Their words:**

[pasted: task brief, about 15 lines — start from local master at 0c50b03 and fix the wrong-branch undo bug (undo on main reported success, created an empty knowledge.json and consumed the undo entry). Reproduce through real Git and solution/bin/norma: record a rule on billing and commit it, switch to main, undo should refuse and leave everything untouched, then switching back to billing should let the same undo succeed exactly once. Decide by whether the checkout holds the recorded change, not the branch name, so a renamed billing still undoes. Cover a two-rule replacement where only part of the expected state is checked out, refused as a whole. Keep plain session undo, `undo <id>`, existing undo records and the protection for hand-edited CLAUDE.md lines. Use the existing real-CLI tests, run the full suite on Python 3.9 and current Python, then ./check, commit locally, report before/after, and leave the demo and remotes untouched.]

**What I did:**

- I added real-binary git tests to `tests/test_undo.py` (built on `BinarySessions`): undo on main without the rule, then on billing once only; a renamed branch; a replacement (x→y) checked out with only x (old commit) or only y (x dropped from the store).
- Before the fix, they failed: on main undo returned `undone`, exit 0. In the replacement case, the first partial branch used up the entry, so the next one said "nothing to undo".
- I fixed `Norma.undo` in `solution/norma/service.py`. A new `_not_checked_out` check requires the added item to be active and each retired item to still be retired in this checkout's store. Otherwise it refuses the whole change, names each gap and writes nothing. A missing CLAUDE.md is now refused instead of raising OSError.
- I ran the full suite: 335 tests OK on Python 3.9.25 and 3.14.10. `./check` passed. I also ran the scenario by hand through the binary in a scratch repo, then deleted the repo.
- I committed locally as 3e376b4. I did not touch the demo or any remote.

**Files changed:** solution/norma/service.py, tests/test_undo.py

**Where it stands:** Done and committed locally (not pushed).
