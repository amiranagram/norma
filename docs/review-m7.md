# M7 review: reliability and architecture (source-led, first pass)

The release candidate is 7400703; the work below is on dev, with append-only commits. Fixes: 8ce5483 (undo)
and fc21503 (piped test verdicts). The frozen scenario commits are beb815a (J4T) and adf261b (J4T2).

## 1. One rule, end to end: where "does it apply?" is decided

The rule traced is Dana's release rule from the demo, with its dry-run exception from the guard e2e. Each
stage has one deciding function:

| Stage | Decides | Function |
|---|---|---|
| Capture | valid, secret-free record; replacement or exception | `service.Norma.record`, `items.validate_record`, `items.consolidation`, `service._unsupported_exception` (+ `intent.supported`) |
| Revision | supersede: retire old, keep its conditions, re-point exceptions | `items.apply_record` |
| Projection | which items become rule files, and where | `projector.projectable`, `projector.render` (skips `items.orphaned`, CLAUDE.md-resident items) |
| Recall (hooks) | task, area and command delivery | `items.active` via `service._deliver`, `deliver_for_prompt`, `deliver_for_command`, `first_write_gate` |
| Enforcement | rule broken, minus covering exceptions | `enforce.enforceable`, `enforce.violations` (skips orphans), `enforce.covered`; side effects in `service.check_guards` |
| Expiry | condition met / reference moved | `lifecycle.check_conditions`, `lifecycle.check_targets`, applied by `service.check_lifecycle` |
| Forget / end | retire with cascade to exceptions, one undo entry | `service._retire_with_undo` (`forget`, `end`, lifecycle "ended") |
| Orphans (old stores) | exception whose rule is gone | `items.orphaned`, `service.retire_orphans` (session start) |
| Undo | revert one change | `service.undo` |

**The predicate is consistent.** "In force" is `status == "active"`, minus orphans, in `items.active`,
`projector.render` and `enforce.violations`. The M6.1 orphan defect (an exception outliving its forgotten rule)
was fixed on both sides: the cascade in `_retire_with_undo` and the read-side guard in `orphaned`. Every
consumer goes through those two functions, so no consumer can disagree.

**Where they intentionally differ:**
- **needs-review:** a rule in needs-review is not delivered, projected or enforced. Yet `orphaned` treats it as
  still in force for its exceptions, so it can be confirmed back without losing them.
  - Consequence (low): the exception is rendered on its own, with no reference to the rule it qualifies.
    Reproduced: rule files then hold only "scripts/stamp.sh --dry-run may always be run directly". That is a
    permission without its prohibition: harmless, but out of context.
- **Command matching:**
  - Delivery accepts either matcher: `scope.command_matches` (naive split) OR `enforce.command_matches` (the
    real tokenizer).
  - Enforcement and exception coverage use only `enforce` (`pattern_argv` and `_simple_commands`), with both
    sides normalised by the same function. So a block and its exception cannot disagree.
  - Delivery is a superset, and it only adds context. No conflicting decision was found.
- **Cross-session expiry (M6.1):** Claude Code loads `.claude/rules/norma/*.md` before the SessionStart hook can
  retire an ended rule. `mark_loaded` records the stale revision as seen, `check_lifecycle` bumps it, and
  `corrections` reports it at the first prompt. That is one correction per affected session, a platform
  ordering limit and not duplicated logic.

## 2. Persistence: interrupted updates and overlapping sessions

**Sound:** every read-modify-write of the store runs under one `flock` (`store.locked`) as load, decide,
save, reconcile. Writes are atomic (temp, fsync, rename), and the secret check precedes every byte.
- Paths checked: `record`, `undo`, `forget`, `end`, `confirm`, `enforce`, `check_lifecycle`, `retire_orphans`,
  `check_guards` (escalation), `sweep`.
- Two sessions therefore cannot lose each other's store updates, and a stale session cannot supersede, narrow,
  confirm or end an item that another session retired: each re-reads under the lock and validates status.
- Generated rule files are regenerated from the store at every session start (`hooks.session_start` calls
  `reconcile`), so an interruption between the store save and the rule files heals itself.

**Defects found:**

| Sev. | Finding | Where | Before → after |
|---|---|---|---|
| High | Undoing an older change revived a rule beside its newer replacement. x→y→z, `norma undo x` left x **and** z active: two contradictory instructions. | `service.undo` | Fixed, 8ce5483: an entry is refused while a later, not-undone change touched the same items; the message names that change. |
| Medium | A plain `norma undo` in one session reverted another session's later change (undo entries had no owner). | `service.undo`, `_append_undo` | Fixed, 8ce5483: entries carry the session id; a plain undo reverts this session's latest. A session with none is told which change to name. No session id (a plain shell): as before. |
| Medium (rare) | An update interrupted between the store save and the CLAUDE.md edit is never repaired. (A) A replacement left the old human line in CLAUDE.md while the rule files gained the new rule: contradiction. Undo refuses (line changed). (B) An interrupted `forget` left the retired rule's line in CLAUDE.md, still loaded every session. | `service.record`, `_retire_with_undo` + `_apply_md_pending`, `check_lifecycle` (rewrite); `projector.reconcile` only owns rule files | **Not fixed** (budget). Reproduced by a kill between the two writes. Suggested structure: `reconcile` also owns Norma's managed CLAUDE.md lines. It removes lines whose id is retired, and rolls a pending replacement forward from its undo entry. Callers that benefit: `record`, `forget`, `end`, lifecycle end and rewrite, `undo`. |
| Low | `prune_sessions` rewrites legacy ledgers **outside** the lock, while `locked()` deletes every `.*.tmp-*` in the sessions dir. A concurrent session's temp file can vanish mid-write (its `os.replace` then fails), and a stale read can overwrite that session's ledger. Upgrade path only. | `service.prune_sessions`, `store._clean_stale_temp` | Not fixed. Fix: take the lock in `prune_sessions`; the invariant "temp files exist only under the lock" then holds for every writer. |
| Low | A human edit to CLAUDE.md saved between Norma's read and its write is overwritten (milliseconds; edits outside the lock). | `_plan_md_edit` → `persist` | Not fixed; inherent to editing a person's file without their lock. |

## 3. Learning: a genuine miss, told apart from correct dismissals

| Trace | What reached Claude | What Norma saw | Verdict |
|---|---|---|---|
| J4L final t1–t3 | `make test` failed (pytest missing), unittest worked | verified pair, lesson offered | **Correct dismissal**: the machine lacked pytest; Claude dismissed the lesson. |
| J4 final t2, S1 | README's root command ran no tests; `cd services/api` worked | every run `… 2>&1 \| tail -15`: unverified, no note | **Missed project lesson.** Learned only in S2, so S2's first run failed the check. **Fixed, fc21503**: a unittest or pytest run piped only through `tail` is judged by its own verdict line. Replaying S1's two recorded calls through 7400703 gives no note; through fc21503 the lesson is offered. |
| J4 final t1, S1 | as t2 | the success came first; the root failure came after, behind `\| tail -8; echo "exit=$?"` (tail's status) | Missed project lesson that remains: with fc21503 the failure is classified correctly, but a failure *after* the success is no recovery. Pairing the reverse order would teach "use the subset that passed" after real regressions, so it is not done. |
| LONG L5 t1–t3 | (m62-long) | no executed failure / failure after success / chained recovery | Kept at the recorded **0/3**. None had a verified recovery. |
| J4T (new) on 7400703 | verified failure (`exit=5`) and verified recovery in all 3 | turn held: S1 ends "don't change any files", which `cues.hold` reads as no file writes, so nothing was journaled | **Correct hold**, by the agreed privacy rule; recording would itself write files. It still costs the lesson. Whether "don't change any files" should mean "leave project files alone" (like "don't change any code") is a product decision. Flagged, not changed. |
| J4T2 t3 on 7400703, t2/t3 on the candidate | recovery inside a call with more steps after the marker, or all variants in one call | exit status not the step's own | **Correct no-lesson** (unverifiable), the same class as L5 t3. |

## 4. Frozen fresh scenario (J4T, J4T2): before and after

The scenario was frozen in beb815a and adf261b, before either fix. Fixture `eval/fixture_tides.sh` is a harbor
tide-table project whose README command runs no checks; only `cd harbor && python3 -m unittest` works. Plugin
arm, haiku, 3 trials each, same harness:

| Scenario | 7400703 (`m7-rc`) | candidate fc21503 (`m7-candidate`) |
|---|---|---|
| J4T (S1 says "don't change any files") | 0/3. Norma held every S1 turn; no lesson. S2 first run: 2 of 3 succeeded on their own. | 0/3. Same hold; S2: 2 of 3. |
| J4T2 (same, without the hold phrase) | 2/3. Stored: observed procedure, scoped `harbor/**` with "tide checks" triggers, not enforced. | 1/3. t1 stored the same kind of lesson; t2 and t3 recoveries were not verifiable (see above). |

All 99 recorded Bash calls from the 12 trials, replayed through both versions' `failures.outcome`, are classified
identically. So the J4T2 difference comes from Claude's command shapes between runs, not from the candidate. No
trial used the shape fc21503 adds; its evidence is the J4 final t2 replay and its unit tests. Results are in
`eval/results/m7-rc/` and `eval/results/m7-candidate/`.

Checker note: `checks_v2.check_j4l` doesn't treat "NO TESTS RAN" as a failure. In J4T2 t3 on 7400703, S2's first
check passed on a root run that ran none (the trial failed anyway: no lesson). The checker stays frozen.

## 5. Exposing Norma's rule checks to a normal shell command

What helps: `enforce.action` and `enforce.violations` are pure, take `(items, action, root)`, and already
normalise commands and patterns with one tokenizer. Root discovery (`find_root`) and the session-less undo
path (8ce5483) work without Claude Code's environment.

What would complicate it:
1. **Three shell parsers:** `enforce._simple_commands` (the real one), `scope.command_matches`/`_argv` (naive
   split, used OR-ed for delivery) and `failures.split_shell`/`signature` (lessons). A `norma check -- <cmd>`
   must use `enforce`'s alone, or it will answer "does a rule apply" differently from the hook. Delivery's
   looser matcher would be the first to retire.
2. **Decision mixed with side effects:** remind-or-block lives in `service.check_guards`, which also counts
   attempts, escalates to blocking (a store write) and marks ledgers. A shell check needs a read-only decision:
   split `check_guards` into a pure `decide(items, attempts, act)` and the recording part, so the CLI can ask
   without counting an attempt.
3. **The hold is per prompt:** `read_only` is set from the prompt text in `hooks.run`. A shell caller has no
   prompt, so the CLI needs its own explicit read-only flag rather than inheriting the hook's notion.
4. **cwd:** hooks pass Claude's cwd. A shell check must pass its own `cwd` to `enforce.action`, or relative
   paths and `cd` chains are judged against the project root.

## 6. Consistency pass (after review)

Decisions taken at review: "don't change any files" stays a complete write hold; both undo fixes stay. Each
defect below was reproduced on the previous code before the change (failing tests, plus a repro script where
noted).

| # | Reproduced failure | Before | After | Commit |
|---|---|---|---|---|
| 1 | Update interrupted between the store save and the CLAUDE.md edit (`e2e/md-interrupt-repro.py`; `tests/test_md_repair.py`, 10 tests) | (A) replacement: old line stays in CLAUDE.md beside the new rule; undo refuses. (B) forget: the retired rule's line stays for good. | An undo entry that edits CLAUDE.md is flagged and marked settled when the write lands. `Norma.settle_md_edits` (run by `reconcile`, so session start, and by `undo`) finishes an unsettled edit if the line is as expected, recognises one that already landed, and keeps a line a person changed, reporting it once in session start's `systemMessage`. A second reconciliation changes nothing; unrelated lines and blocks survive; undo works with or without a reconciliation in between; a held session repairs nothing; writes use `persist` with the original secret check. | 57fea7f |
| 2 | Rule in needs-review, exception delivered alone (`tests/test_review_exception.py`, 4 tests fail on the old code) | "scripts/release.sh --dry-run may run directly" in rule files and hook delivery, without its rule | `items.suspended` (exception whose `k-` parent needs review) joins `items.orphaned` in one predicate `items.in_force`, used by `items.active` (hook delivery, first-write gate, consolidation, session-start count), `projector.render` and `enforce.violations`. The exception keeps status active; `norma status` lists it as waiting; it resumes with the rule on `confirm`. | b4cefae |
| 3 | Writes staged outside the lock (`e2e/lock-race-repro.py`; `tests/test_lock_coordination.py`, 3 tests) | Every writer was checked. Two were unlocked: `prune_sessions` (session start) and `store.ensure_local` (first use, run by `locked()` before the flock). With the write paused between staging and rename, another session's `reconcile` deleted the temp file: `FileNotFoundError`, a hook crash. | `prune_sessions` runs under `_lock()` (nothing in a held session); `locked()` writes `.gitignore` after the flock. A whole-session test asserts that every write under `.norma/`, `.claude/rules/norma/` and to CLAUDE.md holds the lock. | a2a598f |
| 4 | fc21503's `\| tail` verdict against real output (`tests/fixtures/runner_tails.json`: unittest, pytest 8/9, Python 3.9/3.14, 90 runs) | Python 3.9 zero-test run ("Ran 0 tests … OK", exit 0) = success, so it could act as a recovery or clear a failure as transient; all-skipped = success; lone "OK" = success; `pytest -q` (no `=` bars) missed; "OK (expected failures=1)" missed; verdict reported as exit 0 (tail's) | Success only when the runner reports tests that ran and passed (unittest needs its "Ran N tests in Xs" line; pytest a strict summary of counts); zero tests = failed; all-skipped and lone lines decide nothing; a verdict returns code None. Replaying all 2,076 recorded successful Bash calls: 1 differs (a lone "OK" kept by `tail -2`, m61-after2 LONG t2). | 83fa994 |
| 4b | Evaluator ignored zero-test runs | v2.2 accepted "NO TESTS RAN" as S2 success | Checker v2.3; v2.2 still callable; `eval/results/rescore-v2.3.md` shows recorded, v2.2 and v2.3 for all 37 saved J4-family trials: no pass/fail changes; the S2 check flips in 5 already-failing trials. Recorded results unchanged. | e9bb2e6 |

**Live scenarios on the tip** (haiku; logs in `eval/results/m7c-e2e/`, J4T2 in `eval/results/m7c-candidate/`):

| Scenario | Covers | Result |
|---|---|---|
| `claude-md.sh` | 1 | Replacement lands in CLAUDE.md; later human edits survive; in a fresh session a plain `norma undo` is refused (that session made no change, 8ce5483) and Claude runs `norma undo k-…` from the hint: pnpm line back, human edits kept. |
| `exception.sh`, `orphan.sh` | 2 | Exceptions stay attached through revision; forget retires the exception; undo by id restores both; an unrelated rule keeps working. |
| `lifecycle.sh` | 2 | Merge and date expiry retire the rule and its rule file; an ambiguous move sends `k-…` to needs-review and drops it from rule files; unrelated rules stay. |
| `two-sessions.sh` | 3 | Session A corrected once after the merge; session B not bothered; fresh session C clean. |
| `failure-lesson.sh` | 4 | Run 1: no lesson. The recovery was a multi-step call (`cat …; ls …; node --test … \| tail`), which fc21503 and the tip both classify as unverifiable (replayed). Run 2: lesson offered, stored and delivered in the fresh session. Negatives store nothing in both runs. |
| J4T2 (3 trials, checker v2.3) | 4 | 1/3 (7400703: 2/3; fc21503: 1/3). t2 learned and passed. In t1 and t3 the recovery ran inside a multi-step call (more steps before, or after, the marker): unverifiable, the same class as before. |


## Remaining risks

- (Fixed in section 6: the CLAUDE.md interruption, the `prune_sessions` lock, the needs-review exception.)
- The repair handles one interruption per change. If a person edits the very line Norma was about to change,
  Norma keeps the person's line and says so once; it does not merge the two.
- Runner verdicts are read from tool output. A suite that prints a forged "Ran N tests … OK" pair as its last
  lines after failing could still look like a recovery. The effect is limited to a lesson offer that Claude
  judges; it never guards.
- On first use the lock file is created a moment before `.norma/local/.gitignore` (both under `.norma/local/`).
- n = 3 per arm: run-to-run variance in Claude's command shapes dominates the J4T2 numbers.
- "Don't change any files" stays a complete write hold (decided at review).
