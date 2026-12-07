**Their words:**

[pasted: request to check one more attribution boundary on f3d726e with the tally fixture: `cd missing-package && python3 -m unittest discover -s tests` through the real failure hook must not count against unittest or an advisory; control: cd into an existing directory and run a genuinely failing unittest, whose failure must be kept; fix with a focused regression if misattributed, rerun 3.9/3.14 and ./check, commit only if tracked files change, keep the trial scores and demo untouched. About 8 lines]

**What I did:**

- I ran both commands for real in a fresh copy of the tally fixture and fed their real exit codes and output to `bin/norma hook post-tool-use-failure`. On f3d726e the first case was misattributed: it was journaled as `cd missing-package && python3 -m unittest discover -s tests` with exit 1 and counted as an advisory event, although bash's cd error shows the runner never started. The control (`cd tests && python3 -m unittest discover -s .`, a real ImportError, exit 1) was kept in the journal.
- I fixed it in `failures.py`. `failed_step()` takes the exit as the step's own only if every `cd` joined to it by `&&` leads to an existing directory, followed from the hook's cwd; an unresolvable target counts as not leading anywhere. Both calls in `hooks.py` pass the hook's cwd.
- I added a focused regression in `test_failures.py` (real bash cd error, the exit path and the masked-marker path; control with a real failing unittest in an existing directory, journal and tally checked). It fails on f3d726e and passes now. I added the cd condition to TECH-006's attribution sentence.
- After the fix the first case leaves no journal entry and no tally event, and the control is kept with exit 1.
- I found, and did not fix, a separate bug that was already in 245ebba: advisory's TRANSIENT pattern `ENOTFOUND` matches "ModuleNotFoundError" case-insensitively, so a real import failure never counts toward an advisory. That is why the control left no tally event.
- The full suite passed on Python 3.9.25 and 3.14.10 (315 tests each), and ./check said all good. Replaying the six saved tally traces gave unchanged results: the six-test recovery still offers the lesson in all six. I committed locally; no push.

**Files changed:** plugins/norma/norma/failures.py, plugins/norma/norma/hooks.py, tests/test_failures.py, adrs/architecture/TECH-006-lessons-from-verified-recoveries.md, this entry

**Where it stands:** done and committed locally; the ENOTFOUND/ModuleNotFoundError advisory bug is reported, not fixed.
