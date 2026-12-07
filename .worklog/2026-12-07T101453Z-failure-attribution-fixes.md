**Their words:**

[pasted: request to fix two failure-classification bugs from the tally rehearsal, starting at 245ebba: env-prefixed unittest/pytest runs must keep the verdict checks; a failure is attributed to a test step only when the evidence identifies it. Reproduce through the real hook entry points first, use the existing tests, replay the saved tally trace, run the suite on 3.9 and the current Python, run ./check, commit locally, leave the demo, submission layout and public remote untouched. About 15 lines]

**What I did:**

- Before editing, I reproduced both bugs through `bin/norma hook post-tool-use` / `post-tool-use-failure` in throwaway projects and read the ledger, store and tally afterwards. Env-prefixed zero-test (3.9 fixture) and all-skipped runs offered a lesson and retired an advisory. A passing unittest then a failing cat (`;` and `&&`) journaled a unittest failure. A bare hiddenRunFailure flag journaled one too.
- In `failures.py` the runner pattern now accepts leading assignments. `signature()` gains `owns_exit`. The new `failed_step()` names the failed step only from an exit that is the step's own or from the runner's own report (the one report in the output when other steps follow). `outcome()` no longer treats hiddenRunFailure as naming a step; a 0 marker beside the flag is unknown. `masked_failure` is gone.
- In `hooks.py` both failure paths go through `failed_step()`. The journal and the advisory tally use the identified step.
- I added tests in `test_failures.py` (EnvPrefixedRunner, ChainedFailureAttribution, with real unittest runs) and in `test_advisory.py` (a prefixed advisory). I changed one assertion (a 0 marker plus the flag is now unknown) and moved a stray `__main__` guard to the end. The new tests fail on 245ebba and pass now.
- I replayed the six saved session-1 traces with the old and the new code. The genuine six-test recovery still offers the lesson in all six; the documented failure is now journaled on unittest's own report. The original trial scores are unchanged.
- I added two sentences to TECH-006 (the attribution rule; assignments don't change the verdict rule).
- The full suite passed on Python 3.9.25 and 3.14.10 (314 tests each). ./check gave no FAIL; its WARN was about uncommitted worklog entries, which go into this commit. I committed locally; no push.

**Files changed:** plugins/norma/norma/failures.py, plugins/norma/norma/hooks.py, tests/test_failures.py, tests/test_advisory.py, adrs/architecture/TECH-006-lessons-from-verified-recoveries.md, .worklog/ (this entry and the five pending ones)

**Where it stands:** done, committed locally on master, not pushed. The demo, submission layout and remotes are untouched.
