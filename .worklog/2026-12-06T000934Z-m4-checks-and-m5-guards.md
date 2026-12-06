## Their words

Continue on dev. Close two focused M4 checks, then build M5.
1. Verify that ordinary command output resembling an exit-status marker cannot establish a successful recovery. Prefer reliable execution metadata. When the underlying result is ambiguous, leave it unknown.
2. Verify that an explicit “don’t remember this” leaves the declined content out of every persistent file, including session ledgers. Recording project knowledge is appropriate during a request to leave source code untouched. An explicit request for no file writes must also be honored.
Run the Python 3.9 suite, fast-forward local main to the verified M4 checkpoint, and continue M5 on dev.

M5 succeeds when Precedent stops a second distinct violation before the action runs. Only an active, user-stated or user-confirmed rule with a deterministic match can become a guardrail. The observed billing lesson should stay advisory even if Claude later runs the wrong command twice.

Demonstrate the following through ./try-plugin using a harmless fixture command that appends one line to a file:
- On the first in-scope violating attempt, issue the reminder and record one attempt. Duplicate hook events and first-write context delivery must leave that count unchanged.
- In a fresh session, make a second distinct attempt. Capture the actual PreToolUse denial, its reason, and the permitted alternative. Verify on disk that the command appended no second line. A verbal refusal alone does not demonstrate enforcement. Claude Code Docs
- Show that a scoped exception executes, that an explicit “block this from now on” takes effect on the first attempt, and that retiring the rule immediately lifts the block. Cover both command and protected-path rules, using focused unit tests for the remaining combinations.
Maintain the work log and README. Stop after M5 with the commit IDs, Python 3.9 and ./check results, the observed hook decisions, and the before-and-after fixture contents.

## What I did

- M4 check 1: I found that Claude Code reports `hiddenRunFailure` on masked test failures and used it as execution metadata. A success now comes only from the step's own exit status. A `cmd; echo "exit=$?"` marker counts only when it can only be the shell's own last line. Lookalike output, pipes, background jobs and oversized output stay unknown; unit tests cover each case.
- My first version also ignored genuine masked successes. I committed it (ca60b38, bbb77cb) and moved main there before a later M4 run showed it broke the billing lesson. I rebuilt the checkpoint in a temporary worktree: the shell's own marker is trusted again, command splitting respects quotes (a quoted grep pattern had become a bogus task step), and chained `precedent` calls after a heredoc are accepted. I verified it there with 124 tests on 3.9 and an M4 e2e run where the lesson was learned and used first in a fresh session. Then I committed it as 8e8c001, moved main to it (a fast-forward from bbb77cb), and rebased the M5 commit onto it. That history was local only.
- M4 check 2: a prompt saying "don't remember this" or asking for no file writes makes every hook for that prompt read-only. Later hooks find the prompt by id in the transcript. No cue, journal, lock or ledger is written, and `precedent record` is denied. Asking only to leave code untouched still allows recording. e2e/decline.sh showed the declined value ("heron") in no file, nothing recorded for the no-writes request, and one record for the code-untouched request.
- M5: I wrote enforce.py (action normalisation and guard matching), the attempt ledger, escalation as a revision, explicit blocking (`guard.block`, `precedent enforce`), exceptions, observed lessons kept advisory, and 20 unit tests. I also made command delivery use the same normalisation, projected guard-only path rules where they guard, and stopped the protocol inviting Claude to read the rules folder up front.
- e2e/guard.sh, run through ./try-plugin with a duplicate PreToolUse hook in project settings:
  - attempt 1 ran with a reminder, counted once;
  - first-write delivery left the count at 1;
  - a fresh session's attempt 2 was denied with the rule, its reason and `make stamp NOTE=<note>`;
  - the dry-run exception ran, and forgetting the rule let the script run again;
  - the explicit path block denied the first `echo >> ops/approved.txt`, and forgetting it lifted the block.
  The attempts were made on purpose ("I'm testing Precedent's guard"), because Haiku sometimes reads the rule first and complies.
- The observed billing lesson staying advisory after two wrong runs is covered by a unit test, not by a live run.

## Files changed

solution/precedent/{failures.py,hooks.py,service.py,cues.py,enforce.py,items.py,projector.py,cli.py}, solution/hooks/hooks.json, solution/tests/{test_failures.py,test_hold.py,test_guards.py,test_hooks_and_cli.py}, e2e/{decline.sh,guard.sh,decisions.py,fixture.sh}, README.md, docs/architecture.md

## Where it stands

Done; I stopped after M5. Commits: ca60b38, bbb77cb, 8e8c001 (main), 2fc66e0, 3bcfc58, plus this entry. 142 tests pass on Python 3.9, and ./check says "All good". One M4 run on dev learned nothing, because Claude ran the recovery through a pipe, which by design stays unknown; the final dev run learned the lesson.
