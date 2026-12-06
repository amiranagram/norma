# M7 reliability and architecture review (first pass)

## Their words

[pasted: hold submission and improve Norma for three days. 7400703 is the release candidate; append-only commits on dev. Today: a source-led reliability and architecture review, three-hour first pass. (1) Trace one rule through capture, revision, projection, recall, enforcement, expiry, forget and undo; name the deciding functions and where duplicated logic could conflict, starting from the orphan and cross-session expiry defects. (2) Interrupted updates and overlapping sessions: can an older session restore a retired rule, overwrite a newer decision, or leave instructions inconsistent; reproduce before changing. (3) One genuine learning miss (J4 final t1 a candidate); keep LONG L5 0/3; tell a correct dismissal from a missed lesson. (4) Freeze a fresh small scenario in different terminology before fixing; run it on 7400703 and the candidate. Fix up to two high-impact reproducible problems with regression tests; 3.9 suite, ./check, affected live scenarios; report by severity with references, commits, risks, and anything that would complicate exposing the rule checks to a shell command. Stop after this milestone; about 30 lines]

## What I did

- I read the store, service, items, projector, enforce, lifecycle, failures, cues and hooks code and mapped the function that decides each stage. The "in force" predicate (`items.active`, `items.orphaned`) is shared by delivery, rule files and enforcement. Block and exception use one command tokenizer. Every store write is serialized under one flock.
- I reproduced, in code: (a) undo by ID of an older revision revived it beside its newer replacement (x→y→z, undo x: x and z active); (b) a plain `norma undo` in session A reverted session B's later change; (c) an update interrupted between the store save and the CLAUDE.md edit is never repaired (contradictory lines after a replacement; a forgotten rule's line stays in CLAUDE.md); (d) a rule in needs-review stops being delivered while its exception is delivered alone. I found by reading, without reproducing, that `prune_sessions` writes outside the lock while `locked()` deletes temp files.
- I froze J4T (harbor tides fixture, beb815a) before any fix. On 7400703 it scored 0/3: the S1 prompt's "don't change any files" triggers Norma's no-writes hold, so nothing is journaled (the agreed privacy behaviour). I then froze J4T2 without that phrase (adf261b), still before any fix: 2/3 on 7400703.
- Learning miss: J4 final t1 and t2 piped every test run through `| tail`, so Norma never saw a verified failure. Replaying t2's recorded calls through 7400703 gave no lesson note. J4L t1–t3 are correct dismissals (machine-specific). L5 stays 0/3.
- Fix 1 (8ce5483): an undo is refused while a later, not-undone change touched the same items; undo entries carry the session id, and a plain undo reverts this session's own last change. 8 new tests.
- Fix 2 (fc21503): a unittest or pytest run piped only through `tail` is judged by the runner's own verdict line. 4 new tests. The J4 t2 replay now offers the lesson.
- Candidate fc21503 on J4T: 0/3 (the same hold). On J4T2: 1/3. I replayed all 99 recorded Bash calls from the 12 trials through both versions: classified identically, so the J4T2 difference comes from Claude's command shapes.
- I wrote docs/review-m7.md (f42fdb1). Python 3.9 suite: 185 tests OK. ./check: All good. Live e2e orphan.sh and failure-lesson.sh both passed (c5b88e7).
- I used a temporary detached worktree of 7400703 at /tmp/norma-rc for the release-candidate runs and removed it afterwards. I did not touch the demo files, the published repo or the existing history.

## Files changed

- solution/norma/service.py, solution/norma/failures.py, solution/norma/hooks.py, solution/norma/cli.py
- solution/tests/test_undo.py (new), solution/tests/test_failures.py
- eval/run.py, eval/summarize.py, eval/SPEC-M7.md (new), eval/fixture_tides.sh (new)
- eval/results/m7-rc/, eval/results/m7-candidate/, eval/results/m7-e2e/
- e2e/undo-repro.py (new), docs/review-m7.md (new)
- this entry

## Where it stands

Milestone done; stopped for your review as asked. Not fixed (reported): the CLAUDE.md interruption repair, the `prune_sessions` lock, and the needs-review exception context. Waiting on your decision: whether "don't change any files" should hold Norma's writes. Nothing pushed; public master is still 7400703.
