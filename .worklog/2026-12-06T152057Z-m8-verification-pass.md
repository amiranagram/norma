# M8 verification pass

## Their words

[pasted: one short M8 verification pass on dev, append-only, public release and video untouched. (1) Make the README and pre-commit resolver select exactly `norma@norma` enabled for the current project, keep readFromFolder and installPath, exit with a clear diagnostic when missing or ambiguous; test the documented shell blocks with `norma@other` first, no enabled match, and a project-scoped install. (2) Test exception scope against the user's wording: "Only migrations/legacy/README.md is exempt." then stage README.md and README.backfill.sql, only the first passes; separately an explicitly broader exception passes its family; if already handled, keep the tests and leave production code alone. (3) Freeze three independently worded variations before fixes, run them from independent consumers against the same final installed build, verify the executable revision or contents as well as the version, record every outcome. Run the 3.9 suite and ./check; report the final commit, resolver behaviour, exact versus wildcard results and the three live outcomes; stop. About 12 lines]

## What I did

- I froze the three wordings first, before any fix (3ff1829).
- I probed Claude Code 2.1.337 in an isolated config. `enabled` in `plugin list --json` reflects the settings in force in the current directory and is repeated on every entry, other projects' installs included.
- Resolver fix (f0c4cff). The README lookup and hook now keep:
  - only the exact id `norma@norma`, enabled;
  - only installs with no projectPath, or projectPath equal to the repository root.
  
  One path runs. None, or several different paths, give a diagnostic and exit 2. The tests run the README blocks against a stand-in `claude` (norma@other first, another project's install, user plus project, an ambiguous pair, no match). I also ran the block against the real `claude` in the probe config. e2e/upgrade-staged.sh now uses the README block itself.
- Exception wording (0e8a845):
  - Already right before the change: the exact file passes and README.backfill.sql fails; the broader family passes.
  - Gap: with the exact-file wording, a `README*` scope was accepted. The gate now refuses it and names the exact path. Tests run through record, the transcript and the staged check.
- I wrote e2e/variations-staged.sh (451f499) and ran it once with haiku against 451f499 installed from a local HTTPS marketplace. The installed files equal HEAD:solution, apart from Claude Code's `.in_use` marker. Outcomes, recorded as they came out with no fixes after:
  - v1: no check was enabled (Claude read "check my commits" as an audit), so every check exited 0.
  - v2: README.md 0, protected 1, after merge 0, same id; README.backfill.sql 0 too (exception README*).
  - v3: the exception was refused ("can still change"), so README.md 1; protected 1, after merge 0, same id.
- Log in eval/results/m8-verify (e44ce4e). Python 3.9: 242 tests OK. ./check: All good.
- I did not touch the demo files or the video, and pushed nothing.

## Files changed

- README.md, e2e/upgrade-staged.sh, e2e/variations-staged.sh (new), e2e/m8-variations/wordings.txt (new)
- solution/norma/intent.py, solution/norma/service.py
- solution/tests/test_staged_readme.py, solution/tests/test_exception_wording.py (new)
- eval/results/m8-verify/variations.log
- this entry

## Where it stands

Pass done; stopped as asked. Live: 1 of 3 variations fully as expected (v2). v1 and v3 failed for reasons recorded but not fixed: enable wording, and the exception gate's limiting words.
