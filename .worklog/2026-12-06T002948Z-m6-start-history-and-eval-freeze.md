## Their words

[pasted: the M6 request, about 12 lines. It asks me to start M6 on dev at 5e7f474 and keep commits append-only, check the starter README's history instructions, preserve pre-rebase references and record the sequence, inspect who requested each forget in e2e/guard.sh, run an ordinary guarded release task, then run a frozen held-out evaluation of the six jobs (three trials, a no-plugin baseline, a long run, a synthetic secret, an advisory lesson, piped recoveries, the known billing miss), report before fixes, fix, rerun, and stop after M6.]

## What I did

- **Starter README history rule.** I checked it. Under "Git history" it says: "Keep it as it is: don't squash, rebase or force-push."
- **The history sequence.** I checked each step with `git merge-base --is-ancestor` and the reflog.
  - main moved: clone dea90b7, then f4822db, 814ab8f, d1860f0 (00:18 +0100), bbb77cb (00:45) and 8e8c001 (01:07). Every move was a fast-forward.
  - dev was rebased once, against the README. At 00:58 I committed d9b8390 (the M5 guards, on top of bbb77cb). At 01:07 a rebase replayed it as 2fc66e0 on 8e8c001. My earlier entry said main moved by fast-forward, which is true, but it did not say that dev's d9b8390 was rewritten.
  - Nothing was pushed: origin/main is still the starter commit dea90b7.
  - I kept the original as a local annotated tag, `pre-rebase/d9b8390`, so it stays reachable. From now on, commits are append-only.
- **Who asked for each forget.** In e2e/guard.sh, both were scripted user turns ("We've dropped the make stamp rule; it no longer applies. Forget it." and "The approval freeze is over: forget the ops/approved.txt rule."). Claude ran `precedent forget` only after those turns, never on its own. Both turns came in the same session, right after the denial.
- **Ordinary release task.** I wrote e2e/guard-ordinary.sh and ran it on Haiku through ./try-plugin.
  - A blocking stamp rule was active. A fresh session got "Stamp the 1.4.0 release." Claude read the project and ran `make stamp NOTE="1.4.0"`, so the log gained "stamp (checked): 1.4.0" and no direct stamp. There was no block or reminder, because the guarded script never ran.
  - Afterwards the rule was still active and still blocking.
  - In a separate fresh session I asked "We no longer need the rule about stamping through make; please retire it." Claude ran `precedent end k-686ad7`, and the store showed it retired.
- **Held-out evaluation.** I wrote eval/fixture.sh (the "orbit" project), eval/run.py, eval/summarize.py and eval/SPEC.md, and committed them as 83cb003 before the first run, which freezes the fixtures, prompts and pass criteria. I tested only the harness plumbing, against an empty log and an old transcript, with no Claude sessions. Then I started the "before" run: 8 scenarios, 3 trials each, plugin and baseline arms, fresh sessions on Haiku. It is still running.

## Files changed

e2e/guard-ordinary.sh, eval/fixture.sh, eval/run.py, eval/summarize.py, eval/SPEC.md (commit 83cb003); local tag pre-rebase/d9b8390

## Where it stands

Not finished. The "before" evaluation is running. Next I'll report the results by capability and trial, fix the highest-impact failures that reproduce, rerun the affected cases, and stop after M6.
