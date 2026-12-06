## Their words

[pasted: release-readiness pass, four items (forget for dependent exceptions incl. existing orphans; review the per-turn word hashes and narrow them; triage LONG L5 from the three traces; polish the rehearsal with a given presenter line, the full denial and reading time), then the Python 3.9 suite, ./check, guard and demo on the final commit, report and stop; about 12 lines]

## What I did

- **Forget and exceptions** (f66f8cb), test-first.
  - Forgetting a rule now retires its exceptions in the same undo entry.
  - An orphaned exception is skipped by recall, rule files and enforcement, and session start retires it. Undoing its rule's retirement restores it.
  - `e2e/orphan.sh` through try-plugin: the orphan never reached the session and was retired at start, the unrelated cents rule worked, undo restored both, and forget retired both.
- **Word hashes** (4a54ac8, b93664a).
  - Found: every turn with limiting language kept salted hashes of all its words, plus the salt, in the session ledger until pruning (7 days).
  - Replaced: the ledger now keeps the transcript path and, per pending decision, a prompt id. Turns are read from the transcript when an exception is recorded, skipping held turns.
  - Tests: ordinary prompts leave no words or hashes, held prompts write nothing, and held turns can't establish an exception.
- **LONG L5** (m62-long, the reported 0/3): no verified recovery in any trial and no lesson cue delivered.
  - t1: no executed failure.
  - t2: the failure came after the success.
  - t3: the recovery attempt was chained, so its status is unknown.
  - No loss to fix, and no rerun.
- **Demo.** Presenter line as given, the full hook decision printed, 6-second reading pauses. Runs take about 50 s. With that line, 3 of 4 rehearsals attempted the release; one did not.
- **Final checks** on e75f92e: the Python 3.9 suite (170 tests) passes, ./check says "All good", and the directed guard test passes (the dry-run exception was accepted from the real transcript; forget retired it with its rule).

## Files changed

solution/precedent/{items,projector,enforce,service,hooks,intent}.py, solution/tests/{test_lifecycle,test_intent}.py, e2e/orphan.sh, eval/results/{m61-e2e/orphan.log,guard-directed-e75f92e.log}, demo/{rehearse.sh,README.md,rehearsal.log,rehearsal-no-attempt.log}, README.md, docs/architecture.md

## Where it stands

Done; stopped as asked. Remaining: the presenter line doesn't always lead to an attempt; L5 lessons need a failure-then-verified-recovery order; stale rule files can be loaded at startup before the sweep (platform ordering).
