## Their words

[pasted: the M6.1 request (fix the long-run checks, the duplicate revision, J5, expiry behaviour, J4 learning; regressions, a frozen variation, report, stop), about 12 lines]

## What I did

- **Checker.** Versioned the long-run checker as v2, then v2.1 and v2.2, with examples, and rescored the saved runs side by side (`eval/results/rescore-v2.md`, `rescore-j4.md`) before changing production code.
- **Frozen before any fix.** J4L, J4L2 and a fresh variation (VAR).
- **Fixes**, each test-first and committed on dev, append-only:
  - unscoped revisions now replace scoped rules;
  - exceptions follow a superseding rule and end with their rule;
  - a revision keeps the end of the rule it replaces;
  - the agreed expiry notices are restored;
  - new cues for switches, changes of mind and exceptions;
  - a tool's task comes only from the program that runs;
  - a file in a rule's paths is not an area.
- **Runs.** m61-before, m61-after and m61-after2, plus e2e revision and expiry through try-plugin (logs in `eval/results/m61-e2e/`).
- **Docs.** README and architecture updated. Drafted `eval/RESULTS-M6.1.md`.
- **Checks.** The Python 3.9 suite passes and ./check passes.

## Files changed

solution/precedent/{items,service,hooks,cues,failures,scope}.py, solution/tests/*, eval/{checks_v2.py,test_checks.py,rescore.py,rescore_j4.py,run.py,summarize.py,fixture_*.sh,SPEC-M6.1.md,RESULTS-M6.1.md}, eval/results/m61-*, e2e/{revision.sh,expiry.sh,inspect.py,drive.py}, README.md, docs/architecture.md

## Where it stands

Not finished. The final evaluation run (m61-final, plugin arm) is still running. The results document and the final report wait for it.
