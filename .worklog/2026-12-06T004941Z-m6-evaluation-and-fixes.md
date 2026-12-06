## Their words

(No new messages since the previous entry, 2026-12-06T002948Z, which holds the M6 request.)

## What I did

- **Before run.** I ran the frozen held-out evaluation (8 scenarios, 3 trials each, Haiku, fresh sessions) on the M5 code, the plugin arm and the no-plugin baseline.
- **Harness bug.** While analysing the results I found one in my harness. The baseline copied the plugin arm's project after its measured sessions had run, so baseline sessions found the work already done. I fixed it in c21a47f, a separate commit; the criteria did not change. I moved the invalid baselines to `before/invalid-baselines/` and reran them. The J5 baselines were unaffected and kept.
- **Before results.** Plugin vs corrected baseline, on the checks both arms share:

  | Scenario | Plugin | Baseline |
  |---|---|---|
  | J1 | 2/3 | 0/3 |
  | J2a | 2/3 | 0/3 |
  | J2b | 3/3 | 2/3 |
  | J3 | 3/3 | 3/3 |
  | J4 | 3/3 | 3/3 |
  | J5 | 1/3 | 0/3 |
  | J6 | 3/3 | 1/3 |

  On the full criteria, the plugin arm scored J2b 0/3, J4 0/3 and LONG 0/3. Precedent never reminded or blocked by mistake, and the synthetic secret was kept in no Precedent file.
- **Fixes.** I reproduced each failure from the transcripts, wrote a failing test, then fixed it. Fixes 1–3 were built in a worktree (`m6-fixes`) so the running evaluation was not affected; I then merged them into dev (0c1fd3a, a merge commit, no rewrite).
  1. A `precedent record` call with other commands chained to it was refused by Claude Code (288c31f).
  2. No cue for "we run X with Y" (e873eee).
  3. An ended rule was not told to the session in which it ended (e873eee). This changes an M3 design: two lifecycle tests were updated.
  4. No cue for "every … must … until" or for a decision attributed to a named person (5a94d81).
  5. `python3 -m unittest` was not treated as a test run (b269607).
- **Reruns.** I reran the affected scenarios after each round:
  - J1, J2a, J2b, J3 and J6 pass 3/3 on the full criteria.
  - J4 went from 0/3 to 1/3 (the other two trials had no failure to learn from).
  - J5 stays at 1/3; it was not fixed.
  - LONG still fails on the strict criteria. By check: L1 now holds 3/3, L8 is at 1–2/3, and there is one duplicate at L3. Some LONG criteria misfire, and I judged those by hand in RESULTS.md.
- **Directed guard test.** I reran `e2e/guard.sh` on the final code: rc2 was denied, with no rc2 line on disk, and the explicit path block denied the first attempt.
- **Docs.** I wrote `eval/RESULTS.md` and updated the README (Evaluation section, M6 behaviour) and `docs/architecture.md`.

## Files changed

solution/precedent/{hooks.py,cues.py,failures.py}, solution/tests/{test_hooks_and_cli.py,test_lifecycle.py,test_failures.py}, eval/{run.py,RESULTS.md}, eval/results/{before,after,after2,after3}/, eval/results/guard-directed-final.log, README.md, docs/architecture.md

## Where it stands

M6 is done, and I stopped after it, as asked. Still open:
- J5: a fresh session still runs black first in 2/3.
- LONG: a reworded revision duplicated the rule once, and L8 is not reliable.
- Lessons need a real failure, which Haiku often avoids.

Extensions and the demo wait for the user's review.
