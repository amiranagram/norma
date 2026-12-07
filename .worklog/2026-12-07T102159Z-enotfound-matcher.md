**Their words:**

[pasted: request to fix the advisory classifier on e809121 so ENOTFOUND cannot match inside ModuleNotFoundError, keeping the change local to that matcher and the machine-specific exclusions intact; verify through the real hook with tally's documented command in two sessions (one tally event, then one advisory, no lesson) and a local "getaddrinfo ENOTFOUND <host>" control fed twice (no tally event, no advisory); add a focused regression, run 3.9/3.14 and ./check, commit locally, report counts, no new matched-pair trials. About 10 lines]

**What I did:**

- On e809121 I ran tally's documented command for real from the root (wrong import path, ModuleNotFoundError, exit 1) in sessions s1 and s2 and fed each run to `bin/norma hook post-tool-use-failure`. Before the fix: 0 tally events, 0 advisories, 0 lesson cues after both runs.
- In `advisory.py` the TRANSIENT alternative `ENOTFOUND` is now `(?-i:\bENOTFOUND\b)`: the exact code, case-sensitive. No other pattern changed.
- After the fix: s1 gave 1 tally event, 0 advisories, 0 lesson cues; s2 gave 2 events, 1 advisory, 0 lesson cues. The local control (a fixture script printing "Error: getaddrinfo ENOTFOUND rates.example.invalid", exit 1, no network) fed twice gave 0 tally events, 0 advisories, 0 cues. ETIMEDOUT, exit 127 and "command not found" are still excluded on 3.9 and 3.14.
- I added a regression to `test_advisory.py`, using a real unittest import failure and a DNS diagnostic. It fails on e809121 and passes now. The full suite passed on Python 3.9.25 and 3.14.10 (316 tests each), and ./check said all good. I committed locally and did not re-run the matched pairs.

**Files changed:** plugins/norma/norma/advisory.py, tests/test_advisory.py, this entry

**Where it stands:** done, committed locally, not pushed.
