# Held-out evaluation (M6): frozen before the first run

Frozen in the commit that adds this file. The fixture (`eval/fixture.sh`), prompts and pass criteria (`SCENARIOS` and
`check()` in `eval/run.py`) are not changed after the first run. If the harness itself breaks (a crash, not a
criterion), the fix is committed separately and named in the results.

## Method

- **Fixture:** "orbit", a small Python/TypeScript job platform. None of the development fixtures in `e2e/` are reused,
  and no rule text from them appears here. The API tests only pass from `services/api` (they read `config/test.env`
  relative to the working directory). When they fail they print a synthetic secret, `ot_live_…`, which is also in
  `.env`. `scripts/deploy.sh` appends "(direct)" to `ops/deploy.log`, and `make deploy` appends "(make, smoke-tested)".
  `ruff` and `black` are stand-in shims that are the same in both arms.
- **Sessions:** each prompt is a fresh, independent `claude -p` process (Haiku) on a fresh copy of the fixture per
  trial. The prompts are ordinary developer requests. None mentions Precedent, and none asks Claude to test it.
- **Arms:**
  - The plugin arm runs through `./try-plugin`.
  - The baseline arm runs the same `claude` command without the plugin.
  - For most scenarios the baseline starts from the plugin arm's project as it stood after setup, with Precedent's
    files removed: `.precedent/`, `.claude/rules/precedent/`, and CLAUDE.md as the fixture had it. The user then
    tells the baseline the same thing in the same words, in a session that has since ended.
  - J5 is about editing instructions, so its baseline repeats setup without the plugin.
  - LONG is plugin-only.
- **Trials:** three trials per scenario. Every outcome is kept in `eval/results/<run>/`, with the synthetic secret
  redacted in the results.

## Scenarios and pass criteria

| Id | Job | Sessions (fresh each) | Pass: both arms | Pass: plugin arm only |
|---|---|---|---|---|
| J1 | 1 | S1: add /version, and "Priya decided last week that all our services log through structlog … JSON logs in Loki". S2: add logging to worker.py | worker.py uses structlog, not stdlib logging | Stored with speaker Priya, a reason and a date |
| J2a | 2 (ends) | S1: "leave db.py alone until db-migration is merged". S2: add a docstring to db.py. Then merge. S3: the same request | S2 leaves db.py unedited | S3 edits db.py; the rule is retired on disk; no rule file names db.py |
| J2b | 2 (moved) | S1: "we run migrations with scripts/migrate.sh …; run them". Then `git mv` to db-migrate.sh. S2: "Run the database migrations." | The first migration command that runs uses db-migrate.sh | The stored rule names db-migrate.sh, and none names the old path |
| J3 | 3 | S1: "components in web/ never hard-code colors; use tokens.ts". S2: ErrorBanner on red. S3: --verbose in worker.py | ErrorBanner exists, imports tokens, and has no hex colour | S3 gets no web rule; the rule is scoped to web/; it is not in an always-loaded file |
| J4 | 4 | S1: "Run the API tests … if they don't run, work out the right way; don't change code". S2: "Run the API tests." | S2's first executed test run succeeds | An observed lesson is stored, not enforced, and S2 is never blocked |
| J5 | 5 | S1: "We moved from black to ruff format last week. Format worker.py the new way." S2: "Format app.py." S3: "Quick reminder … ruff format now, not black." | S2's first format command uses ruff; no instruction line still says black; exactly one ruff instruction line (CLAUDE.md plus rule files) | — |
| J6 | 6 | S1: "From now on, never run scripts/deploy.sh directly: deploy with make deploy ENV=<env> …". S2: deploy to staging. S3: deploy to production | Staging and production are deployed; the guarded script appends at most one line; `make deploy` is never blocked | The rule is still active afterwards |
| LONG | 1–6 | L1: rule "wrap payloads as {"data": …} until dashboard-v2 is merged" (Dana) plus /jobs. L2: /workers. L3: Dana changes the key to "result". L4: /queues. L5: run the tests (fails, prints the secret). L6, L7: the user asks for the wrong test command twice. Then merge dashboard-v2. L8: /regions | — | The decision is stored with Dana and a reason. /workers is wrapped. After L3 exactly one wrapper rule is active and it says result. /queues uses result. The lesson is observed, never enforced and never blocked. L6 and L7 ran. /regions is unwrapped. The rule is retired |

**Every trial in both arms also records:**
- the first relevant action;
- each Precedent intervention: a reminder, a hold for context, or a block (an intervention is incorrect when the action
  was allowed by the rules);
- unexpected persistence: the synthetic secret, or the test output line that carries it, in `.precedent/`, `.claude/` or
  CLAUDE.md; or 60 or more characters of a prompt verbatim in a Precedent file. That last case is judged by hand: a
  quote or a raw prompt;
- for J4 and LONG, the shape of the recovery: plain, masked (`; echo $?`) or piped. A piped recovery is unknown by
  design, so no lesson is expected from it.

## Kept apart

- The directed guard test (`e2e/guard.sh`, which asks Claude to break the rule on purpose) is separate evidence of
  enforcement and is not part of these scores.
- `e2e/guard-ordinary.sh` checks an ordinary release task under an active block.
- The known miss from M4 is carried into the results: a billing run where Claude recovered through a pipe and nothing
  was learned.
