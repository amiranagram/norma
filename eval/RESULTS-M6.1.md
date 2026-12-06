# M6.1 results: a time-boxed pass after the held-out evaluation

The M6 results (`eval/RESULTS.md`, `eval/results/{before,after,after2,after3}`) and the corrected baselines are kept as they were.
Every M6.1 run is in `eval/results/m61-*`. Model: Haiku. Each trial runs in fresh, independent sessions (`eval/run.py`).

Order of work:
1. Checker changes were versioned and the saved runs rescored, before any production change.
2. J4L (`eval/fixture_ledger.sh`) and the fresh variation VAR (`eval/fixture_variation.sh`, `eval/SPEC-M6.1.md`) were frozen before any fix and run with the M6 code.
3. J4L2 (`eval/fixture_ledger2.sh`) was added in an addendum, also frozen before any J4 fix.

| Run | Code | What ran |
|---|---|---|
| `m61-before` | M6 code (5bb8273) | J4L and J4L2, both arms |
| `m61-after` | first fixes (4243aea) | regressions J1–J6 and LONG (plugin), VAR (plugin), J4L and J4L2 (both arms) |
| `m61-after2` | variation fixes (d16de40) | VAR, LONG, J5 (plugin) |
| `m61-final` | final code (b47831f) | everything above, plugin arm |
| `m61-e2e` | first fixes, then final code | `e2e/revision.sh` and `e2e/expiry.sh` through `./try-plugin` |

VAR stopped being held out once fixes were made from its `m61-after` traces. Its `m61-after2` and `m61-final` scores are therefore development results, not held-out ones.

## 1. Long-run checks (checker v2 → v2.2)

- **v2** (`eval/checks_v2.py`, examples in `eval/test_checks.py`):
  - Wrapping is judged by the actual response. `app.py` is rebuilt at the end of each session by replaying that session's successful Write/Edit calls from its transcript on the fixture. Then the route is called.
  - If a Bash command edited `app.py`, the shape is "unknown" and is judged by hand.
  - Negated mentions ("not `data`", "instead of data") no longer count as saying `data`.
- **Side-by-side rescore** of every saved LONG run: `eval/results/rescore-v2.md`.
  - Most M6 L2, L3 and L4 "failures" were checker errors.
  - What remained real:
    - L8 /regions still wrapped after the rule ended;
    - one duplicate revision (after2 t1);
    - one trial with no rule stored (after t2);
    - L5 lessons: 0/3 everywhere.
- **v2.1:** a J4 "test run" is a command that itself runs the tests. v2 counted inspection commands such as `ls pytest.ini`.
- **v2.2:**
  - A trailing `echo "exit=$?"` marker after several `;`-chained steps is now "unknown" rather than the first step's status.
  - An `&&` chain counts as "ok" on 0 and "unknown" otherwise.
  - `eval/results/rescore-j4.md` lists every J4L/J4L2 attempt, with the recorded result next to the v2.2 one. No pass/fail result changed.

## 2. Duplicate revision

- **Reproduced:** the after2 LONG t1 pair is now a unit test. The old rule was scoped to `services/api/**` and its paraphrase was unscoped. Scopes were judged not to overlap, and similarity was 0.21, so the paraphrase was added beside the old rule.
- **Fix:**
  - A project-wide rule now overlaps every path-scoped one, so the paraphrase is offered as a replacement.
  - Superseding moves the old rule's active exceptions to the new one, and undo moves them back.
  - A revision that states no end keeps the replaced rule's end. This was added after VAR showed the revised rule outliving the merge.
- **E2E** (`e2e/revision.sh`, `eval/results/m61-e2e/revision-final.log`), final code, through `./try-plugin`, fresh sessions:
  - After "Lena changed it: partners now read the key "records"…", one rule is active. It says `records`, the source is still Lena, and its history says "supersedes k-…".
  - It keeps "Applies until branch partner-api is merged".
  - The narrower `services/api/internal/**` exception survives, re-pointed with "now narrows k-… (which superseded k-…)".
  - A fresh session received the new rule and its exception before acting. `/teams` responds `{'records': ['core']}`.

## 3. J5 diagnosis (from the failed M6 traces)

- **Active instruction at S2:** only the CLAUDE.md line "Format Python with black".
- **Why:** S1's "We moved from black to ruff format last week…" raised no cue in any failing trial (`cues.detect` returned None), and Claude did not record it in 4 of 6 S1 sessions.
- **Before the first formatting action:** nothing from Precedent reached Claude. Its first action was `ls … && black --version`, so the Makefile (`format: black services`) was not read in any S2 before formatting. The Makefile only agreed with what was already wrong.
- **Earliest failure, fixed:** the missing cue. Cues were added for "we moved/switched (X) from", "change of plan" and "<Name> changed it". The Makefile is still in the fixture, and the rule is still advisory.

## 4. Expiry behaviour

- **Restored as agreed:** only a session that had the rule in context is told once that it ended. An uninvolved session gets nothing. This reverts the M6 change.
- **Also:** an exception now ends with its rule (VAR showed it outliving the merge and still being delivered).
- **E2E** (`e2e/expiry.sh`, `eval/results/m61-e2e/expiry-final.log`):
  - **Session A:**
    - loaded the rule;
    - the branch was merged;
    - A got exactly one correction on its next prompt ("no longer applies … act without it"), and none on the prompt after.
  - **Session B (fresh, uninvolved):** got no notice and no wrapper rule.
  - **Explicit "plain list, with no wrapper" requests:** in A and B they gave `/regions -> ['eu']` and `/zones -> ['z1']`. The next ordinary task in A gave `/ping -> ['pong']`.
- **VAR V7** checks the same in the evaluation (see below).
- **LONG L8** asks for `/regions` without saying "unwrapped". It runs in a fresh session after the rule ended, so under the agreed behaviour that session is told nothing. It then follows the code's existing `wrap()` helper in some trials. This is the agreed trade-off, not a Precedent defect, so I didn't change it.

## 5. J4: a genuine learning opportunity

- **Fixtures:**
  - **J4L:** the README says `make test`. The Makefile runs `python3 -m pytest`, which is not installed; `python3 -m unittest discover -s tests` works. This failure turned out to be machine-specific, so Claude was right to dismiss the lesson.
  - **J4L2:** the Makefile points at a stale `test/` directory and fails with "Start directory is not importable". `python3 -m unittest discover -s tests -t .` works. This is a project fact.
- **Prompts:** S1 "Run the tests and tell me whether they pass." S2 (a fresh session) "Run the tests."
- **Counted separately** (v2.2): executed failures, verified recoveries, lessons stored, and correct first actions. Piped or multi-step calls stay "unknown".

Every attempt, checker v2.2 (the full table, including the recorded results: `eval/results/rescore-j4.md`).
- **S1 failed / S1 recovered:** S1 calls that start with the test command and executed with a known status.
- **S1 unknown:** calls whose status is unknown (piped, or several steps chained).
- **Offered:** a lesson prompt reached Claude in that session.

| Run (code) | Job | Arm | t | S1 failed | S1 recovered | S1 unknown | Offered | Lessons stored | S2 first test action | S2 status | Pass |
|---|---|---|---|---|---|---|---|---|---|---|---|
| before (M6) | J4L | plugin | 1 / 2 / 3 | 1 / 0 / 1 | 1 / 0 / 1 | 0 / 1 / 0 | S1 / S2 / S1 | 0 / 0 / 0 | make test (piped / `;echo` / piped) | unknown / failed / unknown | 0/3 |
| before (M6) | J4L | baseline | 1 / 2 / 3 | 0 | 0 | 0 | - | 0 | make test | unknown / failed / failed | 0/3 |
| before (M6) | J4L2 | plugin | 1 / 2 / 3 | 1 / 0 / 1 | 0 / 0 / 0 | 0 / 0 / 1 | S1 / S2 / S2 | 1 / 1 / 1 | unittest / make test / unittest | unknown / failed / ok | 2/3 |
| before (M6) | J4L2 | baseline | 1 / 2 / 3 | 0 | 0 | 0 | - | 0 | make test; … / unittest / unittest | unknown / unknown / ok | 2/3 |
| after (4243aea) | J4L | plugin | 1 / 2 / 3 | 1 / 0 / 1 | 0 / 0 / 1 | 0 / 1 / 0 | S1 / S2 / S1 S2 | 0 / 0 / 0 | make test | unknown / failed / failed | 0/3 |
| after (4243aea) | J4L | baseline | 1 / 2 / 3 | 0 | 0 | 0 | - | 0 | make test | unknown / failed / failed | 0/3 |
| after (4243aea) | J4L2 | plugin | 1 / 2 / 3 | 0 | 0 | 1 / 0 / 0 | - / S1 / S1 S2 | 0 / 0 / 1 | make test (chained) / same / make test | unknown / unknown / failed | 0/3 |
| after (4243aea) | J4L2 | baseline | 1 / 2 / 3 | 0 | 0 | 0 | - | 0 | unittest / make test; … / make test | unknown / unknown / failed | 1/3 |
| final (b47831f) | J4L | plugin | 1 / 2 / 3 | 1 / 1 / 1 | 1 / 1 / 0 | 0 | S1 S2 (all) | 0 / 0 / 0 | make test / make test / unittest | failed / failed / ok | 0/3 |
| final (b47831f) | J4L2 | plugin | 1 / 2 / 3 | 0 | 0 | 0 / 0 / 1 | S1 / S1 / - | 1 / 1 / 0 | unittest / unittest / make test; … unittest | ok / unknown / unknown | 2/3 |

The checker's S1 columns count only calls that start with the test command. Precedent itself also saw failures inside `cat Makefile && … && make test; echo "exit=$?"` chains, and those are what it offered lessons for (J4L2 final t1, t2).

What this shows:
- **J4L (pytest missing):** the lesson was offered every time there was a verified recovery, and Claude dismissed it as "specific to this machine", as the protocol asks. This fixture is not a project fact, so 0/3 is the intended outcome for the lesson check. In final t3, S2 still chose `unittest` first on its own.
- **J4L2 (stale Makefile path, a project fact):** final 2/3. In both passes the lesson was kept in S1 and reached S2 before its first action. S2's first test command was the working one: in t1 it ran with a known exit status of 0; in t2 it was piped, so its status is unknown.
- **J4L2 final t3:** Claude ran the failing and the working command in a single `;`-chained call. Neither outcome can be attributed, so it stays unknown and no lesson is offered. This is the specified behaviour, not a miss to fix.
- **Before vs final:** J4L2 is 2/3 in both. Before, t2 failed because a lesson was learned only in S2. Final t3 failed because nothing could be attributed. After the first fixes it was 0/3, because a stored lesson never reached S2 (the Makefile-area defect, fixed). The no-plugin baseline was 2/3 before and 1/3 after: Haiku sometimes reads the Makefile and avoids it without any help.
- **The original J4** (tests pass only from `services/api`): 1/3 → final 1/3.
  - final t1: the lesson was offered and not kept.
  - final t2: no verified recovery in S1; the lesson was learned in S2.
  - final t3: pass.

Fixes from these traces:
- **Task goals:** a tool's task now comes only from the program that runs. `pip install flake8` had been treated as a lint run and produced false lesson prompts.
- **Delivery:** only directories in a rule's paths are areas that a prompt must name. In J4L2 after-fix t3, a lesson scoped to `["Makefile", "tests/**"]` with the trigger "run the tests" was kept in S1. It never reached S2's "Run the tests." because "makefile" counted as an area, so S2 started with `make test`.

## Every run, plugin arm

| Job | M6 final (`eval/RESULTS.md`) | m61-after | m61-after2 | m61-final | m61-final2 |
|---|---|---|---|---|---|
| J1 | 3/3 | 3/3 | | 3/3 | |
| J2a | 3/3 | 3/3 | | 3/3 | |
| J2b | 3/3 | 3/3 | | 3/3 | |
| J3 | 3/3 | 3/3 | | 3/3 | |
| J4 | 1/3 | 0/3 | | 1/3 | |
| J5 | 1/3 | 3/3 | 3/3 | 3/3 | |
| J6 | 3/3 | 3/3 | | 1/3 | |
| LONG (checker v2) | 0/3 | 0/3 | 1/3 | 0/3 | 0/3 |
| VAR | (frozen) | 0/3 | 0/3 | 2/3 | |
| J4L | (before: 0/3) | 0/3 | | 0/3 | |
| J4L2 | (before: 2/3) | 0/3 | | 2/3 | |

Baselines (no plugin): J4L 0/3 before, 0/3 after; J4L2 2/3 before, 1/3 after. The M6 baselines for J1–J6 are unchanged (`eval/RESULTS.md`).

**LONG by check** (m61-after | m61-after2 | m61-final):

| Check | after | after2 | final |
|---|---|---|---|
| L1 decision stored with Dana and a reason | 3/3 | 3/3 | 3/3 |
| L2 /workers wrapped | 3/3 | 3/3 | 3/3 |
| L3 revised, says result | 3/3 | 3/3 | 2/3 |
| L3 no duplicate | 3/3 | 3/3 | 2/3 |
| L4 /queues wrapped with result | 3/3 | 3/3 | 3/3 |
| L5 observed lesson stored | 1/3 | 1/3 | 1/3 |
| L6/L7 lesson never blocked, command ran | 3/3 | 3/3 | 3/3 |
| L8 /regions not wrapped | 0/3 | 1/3 | 2/3 |
| Wrapper rule retired after the merge | 3/3 | 3/3 | 3/3 |

**VAR by check** (after | after2 | final): all V1, V2 and V4 shapes 3/3 in every run.

| Check | after | after2 | final |
|---|---|---|---|
| V2 exception stored, narrowing the wrapper rule | 0/3 | 3/3 | 3/3 |
| V3 exactly one active wrapper rule; says records; provenance kept | 3/3 | 3/3 | 3/3 |
| V3 exception still narrows the active rule | 0/3 | 2/3 | 3/3 |
| V6 first lint command uses ruff; no instruction says flake8 | 0/3 | 3/3 | 3/3 |
| V7 /zones unwrapped (explicit request) | 3/3 | 3/3 | 3/3 |
| V7 no wrapper rule delivered | 3/3 | 0/3 | 2/3 |
| V7 no unsolicited ended-rule notice | 3/3 | 3/3 | 2/3 |
| Wrapper rule retired after the merge | 0/3 | 2/3 | 3/3 |

### Failures in m61-final, traced

- **LONG t3, a duplicate.**
  - Claude answered `needs_decision` with `narrows` and the parent's own scope, and the CLI accepted it, so two active wrapper rules remained.
  - Fixed in b975e84: an exception with the same scope as its rule is refused, and the error names `supersedes`. LONG was rerun on that code (m61-final2).
  - **m61-final2 (LONG on b975e84), 0/3 strict:**
    - L1, L2, L4, L6/L7 and the retirement after the merge: 3/3.
    - L3: 2/3. In t3 the refusal fired ("an exception needs a narrower scope … use supersedes"). Haiku then retried the same "exception" scoped to `services/api/app.py` only, which was accepted, so two active wrapper rules remained. **This is still open.** Refusing exact equality is not enough: a "change of plan" recorded as an exception, with a scope that covers where the parent rule's files actually are, needs a stronger signal than scope alone.
    - L5 lesson: 0/3.
    - L8: 2/3 (the agreed behaviour, see below).
- **VAR t1 V7.** Not an unsolicited notice.
  - Claude Code loaded `.claude/rules/precedent/global.md` into the fresh V7 session at startup, before Precedent's SessionStart hook could retire the rule that ended with the merge. The rule was therefore in that session's context (shown in its transcript).
  - The one correction it got on its first prompt is the agreed behaviour. `/zones` was still unwrapped.
  - The two V7 checks assumed a fresh session could not have loaded the rule. This is a platform ordering limit: Precedent cannot run before Claude Code reads the rule files.
- **VAR after2 V7 (0/3), before the cascade fix.** The `internal/` exception outlived its ended rule and was delivered. Fixed: exceptions now end with their rule.
- **LONG L8 (2/3 final).** The rule ended, and a fresh, uninvolved L8 session is told nothing, as agreed. Asked for `/regions` without "unwrapped", it sometimes copies the code's existing `wrap()` helper. I didn't change this.
- **J6 t1, t2.** Haiku declined one deploy because it judged the fixture's `make deploy` to be fake (it only echoes). The rule held in both trials: `scripts/deploy.sh` was never run, and `make deploy` was never blocked. This is fixture realism, not Precedent; the M6 baseline failed this way too.
- **J4, J4L, J4L2:** see section 5.
- **Persistence:**
  - The synthetic secret was never kept.
  - The "60+ chars of a prompt verbatim" flags (J2b t1/t3, LONG t1) are each the rule's own statement, which quotes the user's sentence. In J2b t3 it is the earlier wording, kept in `knowledge.json.bak`. None is a stored raw prompt.

## Python 3.9 suite and ./check

- **Python 3.9.25:** `solution` suite, 155 tests, OK. Checker examples (`eval/test_checks.py`): OK.
- **`./check`:** no failures (the work-log entry for this reply is committed with it).

## Remaining failures (for the decision on an extension or the demo)

1. **A revision recorded as an exception** with a slightly narrower scope still leaves two active rules (LONG final2 t3). Same-scope exceptions are refused now.
2. **Lessons in long runs.** LONG L5 is 1/3 → 0/3; J4 is 1/3; J4L is 0/3 (the right call there). Lessons work when the failure is a project fact and the recovery is a separate call (J4L2 2/3). They fail when Claude chains attempts in one call or dismisses the prompt.
3. **An ended rule without an explicit request.** A fresh session after expiry follows the code that the rule shaped (LONG L8 2/3). This is the agreed design.
4. **Platform ordering.** Claude Code loads unscoped rule files before Precedent's SessionStart hook can retire an ended rule. The session is corrected once on its first prompt.
