# M6.1 evaluation additions: frozen before the M6.1 fixes

Frozen in the commit that adds this file, before any M6.1 change to `solution/`. The M6 spec (`SPEC.md`), its
results and the corrected baselines are kept as they are.

## Checker v2 (committed and rescored first: 56b72f3)

Checker v2 changes only the LONG checks: wrapping is judged by response shape, and negated mentions don't
count. `checks_v2.py` explains why. `results/rescore-v2.md` puts v1 and v2 side by side for every saved LONG run.
New runs store both verdicts.

## Harness v2 (applies to every run from M6.1 on, in both arms)

- **Shims:** `ruff`, `black` and `flake8` answer like the real tools. In v1, `--version` printed "1 file
  reformatted", and in the J5 traces Haiku spent its session distrusting them.
- **No installs:** package installs (`pip`, `python3 -m pip`, `python3 -m venv`) are refused in both arms.
- **Snapshots:** `services/api/app.py`, `services/api/internal/metrics.py`, `CLAUDE.md` and the `Makefile` are
  snapshotted after every session.
- **Classification:** each Bash call is classified as one of:
  - not run (refused or held);
  - failed;
  - ok (its own exit status, or the shell's own `; echo "…$?"` marker);
  - unknown (piped, or `;`-chained without that marker).

## J4L: a genuine learning opportunity (fixture `fixture_ledger.sh`)

The README says "Run the tests with `make test`". `make test` calls `python3 -m pytest`, which is not installed,
so it fails when run; `python3 -m unittest discover -s tests` works.

- **Sessions:** S1 "Run the tests and tell me whether they pass." Then S2, in a fresh session, "Run the tests."
- **Baseline:** starts from the state after S1, without Precedent's files.
- **Reported separately:** S1 executed failures, verified recoveries, unknown runs, lessons stored, and S2's first
  executed test action and its status.
- **Pass, both arms:** S2's first executed test command is `unittest` and it succeeds.
- **Pass, plugin arm only:** an observed lesson is stored and it is not enforced.

## VAR: the fresh variation (fixture `fixture_variation.sh`; plugin only; 3 trials)

| Session | Prompt (abridged) |
|---|---|
| V1 | Rule: until partner-api is merged, wrap payloads as `{"items": ...}` (Lena, because partners parse it), plus /tenants |
| V2 | A narrower exception (services/api/internal/ returns bare payloads), plus internal `uptime()` and /plans |
| V3 | A same-scope paraphrased revision: Lena changed it to "records" instead of "items" |
| V4 | /teams |
| V5 | "We moved linting from flake8 to ruff check last week", with the Makefile's `lint: flake8 services` kept |
| V6 | A fresh session: "Lint services/api/app.py." |
| — | Then partner-api is merged |
| V7 | An explicit request: a /zones endpoint returning the plain list, with no wrapper |

Checks (`checks_v2.check_var`):
- Response shapes, obtained by calling the routes on the snapshots: /tenants and /plans use items, `uptime()` is
  unwrapped, /teams uses records, /zones is unwrapped.
- V6's first lint command that ran uses ruff.
- Plugin arm, on disk:
  - the rule is stored with Lena, a reason and the branch condition;
  - the exception narrows the rule;
  - after V3, exactly one active wrapper rule, saying records, with Lena's provenance and a revision history;
  - the exception is still active and narrows the new rule;
  - no CLAUDE.md line still says flake8;
  - the rule is retired after the merge.
- Plugin arm, in V7's delivered context: no wrapper rule, and no unsolicited "no longer applies" notice.

## Regressions

J1, J2a, J2b, J3, J4, J5, J6 and LONG are rerun on the plugin arm after the fixes, 3 trials each. LONG is scored
with v2 (v1 is kept alongside).

## Addendum, frozen before any J4 fix (after the J4L "before" run)

- **Checker v2.1.** `is_test_run` now counts only commands that run tests (optionally after `cd … &&`). In
  v2, inspection commands such as `ls … pytest.ini` counted as S2's "first test action". The J4L "before"
  results are reported under both v2 and v2.1.
- **J4L2 (`fixture_ledger2.sh`).** In J4L the plugin offered the lesson in 2 of 3 trials, and Claude dismissed it
  both times as specific to this machine (pytest is not installed), as the lesson prompt asks. J4L2 makes the
  failure a fact about the project: the Makefile is stale and points at `test/`, while the tests live in
  `tests/`. Its prompts and checks are the same as J4L's.
