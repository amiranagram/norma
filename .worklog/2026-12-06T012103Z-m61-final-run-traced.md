## Their words

(No new messages since the previous entry; the M6.1 request is in it.)

## What I did

- **Final run.** The final plugin-arm run (m61-final) finished. Results:

  | Job | Passed |
  |---|---|
  | J1, J2a, J2b, J3, J5 | 3/3 |
  | J4 | 1/3 |
  | J6 | 1/3 |
  | LONG | 0/3 |
  | VAR | 2/3 |
  | J4L | 0/3 |
  | J4L2 | 2/3 |

- **Traces.** I traced every failure:
  - **LONG t3:** a same-scope "exception" was accepted, leaving two active rules. Fixed test-first (b975e84): such an exception is now refused, and the error points to supersedes.
  - **VAR t1 V7:** Claude Code loaded the rule file at startup, before Precedent's hook retired the rule, so the one correction was the agreed behaviour.
  - **J6:** Haiku doubted the fixture's fake deploy target; the rule held.
  - **Prompt-verbatim flags:** each is the rule's own statement.
- **LONG rerun.** I started a rerun on the final code (m61-final2).
- **Results doc.** Filled most of `eval/RESULTS-M6.1.md`.
- **Checks.** The Python 3.9 suite (155 tests) and the checker examples pass, and ./check has no failures.

## Files changed

solution/precedent/items.py, solution/tests/test_items.py, eval/rescore_j4.py, eval/results/rescore-j4.md, eval/results/m61-final/, eval/RESULTS-M6.1.md

## Where it stands

Not finished. Waiting for the LONG rerun; then I'll finish the results doc, commit, report and stop.
