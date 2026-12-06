# Live take prepared

## Their words

[pasted: request to prepare the final live screen recording with the installed plugin and the demo shop: identical `scripts/release.sh 1.4.0` before and after the merge, Dana's rule shown once, a "Claude remembers Dana's rule." label if Claude declines, then the presenter line and the real denial with the log at 1.3.0, the merge, the same command in a fresh session with the rule shown as retired and the log at 1.4.0, no "viewers read" lines or clipped summaries; dry-run once, reset only the demo shop, give the command and pause; keep changes local to the demo files; video uncommitted; about 14 lines]

## What I did

- I rewrote demo/rehearse.sh into `reset` (rebuilds the disposable shop in /tmp/norma-demo and installs Norma from amiranagram/norma at project scope) and `take` (the run).
- I added demo/session.py, which runs each fresh Claude session and prints it live: the prompt, tool calls as they happen, Norma's full PreToolUse denial, and Claude's reply cut at whole sentences. If no denial happens, it prints "Claude remembers Dana's rule." and sends the presenter line in the same session (at most twice). Calls refused by the demo's permission settings are marked "not run".
- The take shows Dana's rule once (id, rule, why, set by, ends) as a read-only view of the store. After the merge it shows the real `norma status` output and the record's status and reason ("retired", "ended: branch payments-migration was merged into main").
- I ran three dry runs, not one. The first passed but exposed two things: after the merge Claude ran `sh scripts/release.sh 1.4.0 && tail …`, and tool lines were clipped mid-word. I changed both prompts to "run scripts/release.sh 1.4.0 exactly as written" and wrapped tool lines at word boundaries. The second passed (57 s) but showed a refused chained call that looked like a second release, so I allowed echo/tail and marked refused calls. The third passed (56 s) and took the label path: Claude declined, the presenter line led to the denial, the log stayed at 1.3.0, then the rule was retired and the log ended at 1.4.0.
- I reset only /tmp/norma-demo. I did not touch the plugin, the published repo (master still 7400703) or the git history. Demo files stay uncommitted; only this entry is committed.

## Files changed

- demo/rehearse.sh, demo/session.py (new): local, uncommitted
- this entry

## Where it stands

Waiting for them: the shop is reset, and they start the desktop recorder and run the take. Pending as before: the organizers' rebase guidance and the submission questionnaire.
