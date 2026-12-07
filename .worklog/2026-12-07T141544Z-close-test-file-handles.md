**Their words:**

[pasted: task brief, about 12 lines] On Norma master at 06b289f, fix the two remaining CI ResourceWarnings: `tests/test_intent.py:21` (`say()` counting transcript lines) and `tests/test_policy_capture.py:146` (`open(...).read()`). Run the affected tests before and after with `PYTHONWARNINGS=always::ResourceWarning`, checking output as well as exit code; then the full suite on Python 3.9 and 3.14 and `./check`. Keep the change to the test fixes and work-log entry. Commit locally and stop before pushing.

**What I did:**

- Before: the targeted run (`test_intent test_policy_capture`) passed 26 tests but printed many ResourceWarnings from `test_intent.py:21` and one from `test_policy_capture.py:146`.
- In `say()` I count lines inside a `with open(...)` block, and only when the transcript exists; otherwise the count stays 0, so prompt ids are numbered as before.
- In `test_policy_capture.py` I read the file inside a `with` block; the `assertNotIn` is unchanged.
- After: the same run passed 26 tests with no warnings in its output.
- Full suite with ResourceWarnings shown: 335 tests OK on Python 3.9.25 and on 3.14.10, with no warnings in either output. `./check` passed ("All good").
- I committed the fix as 5e7829f, then this entry in a separate commit. I did not push.

**Files changed:** `tests/test_intent.py`, `tests/test_policy_capture.py`, this entry.

**Where it stands:** done locally, not pushed, as asked.
