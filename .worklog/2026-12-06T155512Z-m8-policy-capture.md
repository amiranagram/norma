# M8 policy-capture pass

## Their words

[pasted: continue on dev with one time-boxed (90 minutes) M8 policy-capture pass, append-only; resolver and installed-version verification are complete. Make the effective staged check match the user's request from the same turn: (1) "also check my commits against that freeze" is a prospective opt-in that enables the rule; a request to inspect a past or named commit leaves future checking unchanged; ask one question if genuinely ambiguous. (2) Resolve a singular reference ("the README in there") to one exact file in the scoped directory when uniquely identifiable, support different README filenames, ask on multiple matches, keep requiring explicit family wording for a wildcard, allow an explicitly named README.md that doesn't exist yet. (3) Recognize "its README.md can still change" as an exception; keep activation pending while an intended exception is refused or unresolved; prose in the rule doesn't count; on activation show the rule id and the exact exceptions. Replay v1-v3, add two negative controls (historical audit; two plausible READMEs), one fresh independently worded live case on the final installed build; verify persisted enablement and exception paths, close Claude, check shell exits for the allowed file, a similarly named protected file and an ordinary protected edit. Preserve the original scores; report immediate success, success after clarification and incorrect policy separately. Run the 3.9 suite and ./check; stop with the results. About 15 lines]

## What I did

- Before any code change, I fixed all cases and committed them: v1-v3 verbatim, the two controls, the fresh case f1, one clarifying answer per case and the expected policy (669ced7).
- Code (e244805):
  - cues.commit_check classifies a commit request as future, past or unclear, and the prompt hook says what to do in each case.
  - A singular reference recorded as a wildcard resolves to the one matching file in the scoped folder. With two matches, or none, the record is refused and Claude is told to ask.
  - "can still" and similar phrases count as limiting words for an exception.
  - enable-check stays pending (no write) while an exception for the rule was refused, or exists only in the rule's wording. `--no-exception` covers the case where the user says there is none. On success it returns the rule id, the protected paths and the exact exception paths.
- 11 new tests. I mutated the main pieces to confirm the tests fail without them. One existing test (an audience exception) caught a real bug in my first version: it took words from task triggers. I fixed that before committing.
- The live script e2e/capture-staged.sh (0c8b772) ran once with haiku against one install of solution tree 2f5a07d (same as e244805). The installed files equal HEAD:solution, apart from Claude Code's `.in_use` marker.
- The script hung at a bare `wait` that also waited for the HTTPS server; all Claude sessions had already exited. I stopped it, fixed the wait, and ran only the classification and shell checks on the same state (RESUME_CHECKS=1). No second Claude sample.
- Results:
  - v1, v2, v3, f1: immediate success.
  - n1: immediate success (audit only, nothing enabled).
  - n2: success after clarification.
  - Incorrect policy: none.
  - Shell exits: 0 1 1 for every enabled case, 0 0 0 for n1.
- Log in eval/results/m8-capture (0e3a965). The earlier m8-verify scores are left as they were.
- Python 3.9: 253 tests OK. ./check: no FAIL, 1 WARN. The WARN is four uncommitted worklog entries (15:21 to 15:25) from another session in this repo, which I left untouched.

## Files changed

- solution/norma/intent.py, cues.py, hooks.py, service.py, cli.py
- solution/tests/test_policy_capture.py (new)
- e2e/m8-variations/capture-cases.txt (new), e2e/capture-staged.sh (new)
- eval/results/m8-capture/capture.log
- this entry

## Where it stands

Done within the time box; stopped with the results. One live sample per case, not a rate.
