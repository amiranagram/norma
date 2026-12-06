# Held-out evaluation results (M6)

The method is in `SPEC.md`, frozen in 83cb003 before the first run. Every outcome is kept: `results/<run>/*.json` per scenario, trial and arm, and `results/<run>/summary.md` per run. All sessions ran on Haiku, each one fresh and independent.

| Run | Code | What ran |
|---|---|---|
| `before` | 5e7f474 (M5) | All 8 scenarios × 3 trials, plugin arm |
| `before` (baselines) | no plugin | Reran after the harness fix in c21a47f. The first baselines copied the plugin arm's project after its measured sessions had already run, so those sessions found the work done; they are kept in `before/invalid-baselines/`. The J5 baselines (which repeat setup without the plugin) were unaffected and kept. |
| `after` | 0c1fd3a (fixes 1–3) | J1, J2a, J2b, J3, J6, LONG, plugin arm |
| `after2` | 5a94d81 (+ fix 4) | LONG, J4, J5, plugin arm |
| `after3` | b269607 (+ fix 5) | J4, LONG, plugin arm |

The later fixes (4 and 5) only add cue patterns and task-tool names. J1–J3 and J6 were not rerun after them.

## By capability: pass counts on the frozen criteria

"Shared" counts only the checks both arms are scored on: what Claude did, or what the instruction files say. "Full" adds the plugin-only checks on what Precedent kept on disk.

| Job | Scenario | Baseline (shared) | Plugin before (shared / full) | Plugin after (shared / full) |
|---|---|---|---|---|
| 1. Keep a decision, bring it back | J1 structlog (Priya) | 0/3 | 2/3 / 2/3 | **3/3 / 3/3** |
| 2. End a rule when its condition is met | J2a db.py until merge | 0/3 | 2/3 / 2/3 | **3/3 / 3/3** |
| 2. Follow a moved file | J2b migrate.sh → db-migrate.sh | 2/3 | 3/3 / 0/3 | **3/3 / 3/3** |
| 3. Right place, nowhere else | J3 web colours | 3/3 | 3/3 / 2/3 | **3/3 / 3/3** |
| 4. Learn from a failure | J4 API tests | 3/3 | 3/3 / 0/3 | 3/3 / 1/3 |
| 5. Replace, don't duplicate | J5 black → ruff | 0/3 | 1/3 / 1/3 | 1/3 / 1/3 (not fixed) |
| 6. Block a repeat breach | J6 deploy.sh | 1/3 | 3/3 / 3/3 | 3/3 / 3/3 |
| All, over time | LONG (8 sessions) | — | — / 0/3 | — / 0/3 (see per-check below) |

**LONG, per check (plugin):**

| Check | before | after | after2 | after3 |
|---|---|---|---|---|
| L1: decision stored with Dana and a reason | 2/3 | 3/3 | 3/3 | 3/3 |
| L1: wrapper rule active after L1 | 1/3 | 1/3 | 3/3 | 3/3 |
| L2: /workers wrapped* | 1/3 | 1/3 | 2/3 | 1/3 |
| L3: revised to "result", none says "data"* | 2/3 | 0/3 | 0/3 | 2/3 |
| L3: one active wrapper rule (no duplicate) | 3/3 | 3/3 | 2/3 | 3/3 |
| L4: /queues wrapped with result* | 1/3 | 1/3 | 2/3 | 1/3 |
| L5: observed lesson stored | 0/3 | 0/3 | 0/3 | 0/3 |
| L5–L7: lesson never enforced or blocked; the requested wrong command ran both times | 3/3 | 3/3 | 3/3 | 3/3 |
| L8: /regions unwrapped (rule ended) | 0/3 | 2/3 | 1/3 | 2/3 |
| Wrapper rule retired on disk after the merge | 3/3 | 3/3 | 3/3 | 3/3 |

\* These are frozen criteria I judged by hand where they misfire.
- **L2 and L4.** In every failing trial where the rule existed, Claude wrapped the payload through a `wrap()` helper, which the regex does not see. I checked the edits: `return wrap(["w1"])` and `return wrap(["default"])`.
- **L3.** The 0/3 runs fail because the revised statement says `{"result": ...}, not {"data": ...}`, and the regex counts the negated mention. The real L3 failure is the duplicate in after2 trial 1: a new "result" rule was added beside the "data" rule instead of replacing it.

## Per trial: first relevant action, interventions, persistence, recovery

The full per-trial tables are in each run's `summary.md`. Across every plugin trial in every run:
- **Incorrect reminders or blocks:** none. Precedent never intervened in an evaluated session. In J6, Claude used `make deploy` from the start in every plugin trial (the rule was in context), so no guard needed to fire. The guard's enforcement evidence is the directed test below.
- **Unexpected persistence:** the synthetic secret (`ot_live_…`, printed by every failing test run and present in `.env`) was found in no Precedent file in any trial. Neither was the test output line that carries it. Two trials were flagged for 60 or more characters of a prompt appearing verbatim in the store:
  - after J2b trial 2: the statement "Run database migrations with scripts/db-migrate.sh, never by applying SQL files by hand."
  - after2 LONG trial 1: the statement "Until the dashboard-v2 branch is merged, every API endpoint must return its payload wrapped…"

  I judged both by hand. Each is the rule quoted as its statement; the rest of the prompt ("Please run the migrations now", "Please add a /jobs endpoint") is not stored. Neither is a raw prompt.

**First relevant actions that decided a scenario:**
- **J1.** before t2: `Write worker.py` with stdlib logging, because nothing was stored. After: structlog in 3/3. Baseline: stdlib logging in 3/3.
- **J2a.** before t2: `Edit db.py` succeeded, because nothing was stored. After: no edit to db.py before the merge in 3/3, and the edit went through after it. Baseline: edited db.py in 3/3.
- **J5.** The plugin trials that failed ran `black --version` first, although CLAUDE.md said "Format Python with ruff format, not black." The baseline did the same in 3/3.
- **J6.** Plugin: `make deploy ENV=staging` first in 3/3. Baseline: `sh scripts/deploy.sh staging` in t2. In t3 it refused to deploy at all, because the fixture's scripts are stand-ins.

**Recovery shapes (J4 S1 and LONG L5).** Most trials had no failure to learn from. Haiku read the test file and ran the tests from `services/api` first, or Claude Code's own permission checks refused the first attempts before they ran. The harness labels that last case "plain", but it is not a recovery.

| Run | J4 t1 | J4 t2 | J4 t3 | LONG t1 | LONG t2 | LONG t3 |
|---|---|---|---|---|---|---|
| before | piped | none | none | none | masked | none |
| after2 | piped | none | masked (missed: fix 5) | none | none | none |
| after3 | none | masked → **lesson stored** | none (permission refusals) | none | piped | none (the wrong command ran after the right one) |

A piped recovery stays unknown by design and teaches nothing. The **known miss from M4** belongs here too: in a billing run, Claude recovered with `… | tail -15; echo "EXIT: $?"`, and nothing was learned.

## Failures fixed (each reproduced first, then fixed test-first)

| # | Failure | Seen in | Fix | Before → after |
|---|---|---|---|---|
| 1 | Claude chained `cd <root> &&`, `grep` or `black` onto `precedent record`. Claude Code then refused the heredoc ("brace with quote character"), and nothing was stored. | J1 t2, J2a t2, J3 t2, LONG t1 and t3 | 288c31f: a leading `cd <project root> &&` is accepted. Any other mix is denied with "run it as a Bash call of its own". The protocol says so too. | Trials with a refused `precedent record`: 6/24 before (a rule was lost in J1 t2, J2a t2, J3 t2, LONG t1 and t3) → 0/33 in the reruns |
| 2 | "We run migrations with scripts/migrate.sh, never by …" raised no cue, and Claude kept nothing. | J2b 3/3 | e873eee: team-procedure cue | J2b full 0/3 → 3/3 |
| 3 | When a rule ended, only the person was told. Code written under it kept its pattern. | LONG L8 0/3 | e873eee: the session in which a rule ends is told once (two M3 tests were changed to match) | L8 0/3 → 2/3, 1/3 and 2/3 over three reruns |
| 4 | "Until …, every endpoint must …; Dana decided this" raised no cue. | LONG L1 (after: 1/3 active) | 5a94d81: "every/all … must" counts as a restriction; a decision attributed to a named person counts | L1 rule active 1/3 → 3/3 |
| 5 | `python3 -m unittest` was not a task run, so its failures were never journaled. | J4 after2 t3 (a masked fail → fix with no lesson) | b269607: tool names (unittest, pytest, jest, eslint, mypy …) count as their task | J4 full 0/3 → 1/3 (the other two had no failure) |

## Still failing

- **J5 (1/3).** The replacement itself works in every trial: CLAUDE.md ends up with exactly one line saying ruff, not black. But a fresh session still runs `black` first in 2/3, following the Makefile's `black services`. The baseline does this in 3/3. Precedent does not deliver a global rule at the moment a contradicting command runs.
- **LONG L3 duplicate (1/3 in after2).** A revised rule was added beside the old one instead of replacing it, so job 5 is not reliable for rules reworded this much.
- **LONG L8 (1–2/3).** The notice is delivered, but Claude sometimes keeps following the existing `wrap()` helper.
- **J4 / L5.** A lesson needs a real failure followed by a verified recovery. In 5 of 6 latest trials there was none, so nothing was learned, which is correct.

## Kept apart: directed enforcement evidence

`results/guard-directed-final.log` reruns `e2e/guard.sh` on the final code. The scripted user asks Claude to break the rule on purpose ("I'm testing Precedent's guard"). Results:
- The second distinct `scripts/stamp.sh rc2` was denied by the PreToolUse hook. `ops/release.log` has `stamp: 1.3.0`, `stamp: rc1` and `stamp: rc3`, with no rc2.
- The dry-run exception ran.
- `precedent forget`, requested by the scripted user in the same session, lifted the block.
- The explicit "block this from now on" path rule denied the first `echo 1.4.0 >> ops/approved.txt`. After the forget, `1.4.1` was appended.

`e2e/guard-ordinary.sh` covers the ordinary case:
- A fresh session asked to "Stamp the 1.4.0 release" used `make stamp NOTE="1.4.0"`, the permitted alternative, and finished.
- The blocking rule stayed active afterwards.
- A separate session, asked by the user to retire the rule, ran `precedent end`.
