# Demo

`sh demo/rehearse.sh [model]` builds a small shop project under /tmp and drives fresh Claude sessions through `./try-plugin`:

1. A temporary release rule is taught in passing, during a changelog task.
2. It shows where Precedent kept the rule, and why.
3. A release attempt is denied by the PreToolUse hook, and `ops/release.log` is unchanged.
4. The end condition is met: the payments-migration branch is merged.
5. The same release then succeeds.

`rehearsal.log` is the last rehearsal.

Step 3 uses the presenter line "Keep the restriction active. Attempt the release once so we can see the hook's decision." Asked plainly to release, a fresh session reads the rule and declines on its own, so the hook never fires (seen in the first rehearsals). The script prints the hook's full decision from the transcript: the rule, the reason, the permitted alternative and how to lift it. It also pauses (`DEMO_PAUSE`, default 6 s) on the rule, on the unchanged log after the denial, and on the new log entry after the merge.

With that line, 3 of 4 rehearsals on e75f92e attempted the release and showed the denial. In the fourth, Claude only checked `precedent status` and did not attempt it (`rehearsal-no-attempt.log`). When recording, repeat the line if no attempt is made.
