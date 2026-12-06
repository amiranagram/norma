## Their words

[pasted: request to spend at most 60–90 minutes on the revision-as-exception defect (start from m61-final2 LONG t3; tie needs_decision retries to the original decision; a smaller path from Claude is not evidence; users can establish exceptions in ordinary language; verify replacement, genuine exception and ambiguity; replay plus one fresh paraphrase through ./try-plugin; report L3 separately from L5 and overall; Python 3.9 suite, ./check and the directed guard test on the final commit; append-only), then rehearse a demo under three minutes, about 20 lines]

## What I did

- **Reproduced the defect.** I read LONG final2 t3. The user's turn limited nothing; Claude's same-scope `narrows` was refused, then its `services/api/app.py` retry was accepted.
- **Fixed it (889fcd1), test-first.**
  - Each user turn leaves only a "limited something" flag and salted word hashes in the session ledger, never the text.
  - `needs_decision` notes a pending decision tied to the turn that raised it.
  - `narrows` needs the user's own limiting words naming a place, command or audience the parent lacks.
  - Otherwise nothing changes, and Claude is told to supersede, or to ask one question.
- **Tests.** Replacement (including the replayed failing case), a genuine exception (in the same turn, by later clarification, and for an audience), ambiguity, and no raw text stored. Without the check, 3 of them fail.
- **e2e.** `e2e/exception.sh` through try-plugin: the replayed L3 turn and a fresh paraphrase both ended as replacements. Provenance, the end condition and the internal/ exception were kept, and a fresh sibling endpoint got the `result` wrapper. I also added a cue for "Dana's changed her mind".
- **LONG on the fix (3 trials).**
  - L3: 3/3; Claude superseded on its first retry.
  - L5: 0/3.
  - Overall: 0/3 (L5, and L8 1/3).
- **Guard regression found and fixed.** The directed guard test on 889fcd1 caught a regression: the dry-run exception was refused. I fixed it (cda1c87: command scopes, the whole limiting turn, permission phrasing). The guard test then passed: rc2 denied, the log unchanged, the dry run allowed, the path block held.
- **Final checks.** The Python 3.9 suite (165 tests) passes and ./check says "All good".
- **Demo.** Wrote `demo/rehearse.sh` and rehearsed three times.
  - Rehearsals 1 and 2: no real denial, because the fresh session declined on its own.
  - Rehearsal 3: the user asked to try anyway. It passed in 27 s: rule kept in passing, where and why shown, a PreToolUse denial with `ops/release.log` unchanged, the merge, then the same release succeeding.

## Files changed

solution/precedent/{intent.py,service.py,hooks.py,cues.py}, solution/tests/{test_intent.py,test_hooks_and_cli.py}, e2e/exception.sh, eval/results/{m62-long/,m61-e2e/exception.log,guard-directed-m62.log}, docs/architecture.md, demo/{rehearse.sh,README.md,rehearsal.log}

## Where it stands

Done. Product work stopped well inside the time limit. Still open: L5 lessons in LONG (0/3), and the exception of a forgotten (not ended) rule stays active. Waiting for them.
