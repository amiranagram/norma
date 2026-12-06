# M8 installation and end-to-end pass

## Their words

[pasted: M8 is accepted. Keep the staged policy authoritative, also when a commit deliberately changes a rule and the affected files together; add a regression and explain it briefly in the README. One focused installation and end-to-end pass on dev; append-only commits; leave the public branch and the submission video untouched. (1) Replace the hardcoded marketplace path in the README with the simplest verified way to invoke the Norma enabled for the current project, starting with `claude plugin list --json`; verify installPath, readFromFolder and project scope on the supported Claude Code version; keep the clone invocation as an alternative. (2) Test the upgrade in an isolated consumer from 7400703 to the candidate; verify which binary a fresh Claude session uses and which an ordinary shell uses; check the documented update delivers M8; pre-commit instructions: run `check --staged` once successfully first, and keep any existing hook. (3) Prove the feature once without hand-seeding `norma record`: tell Claude in ordinary language that migrations/legacy/ is frozen until a branch merges, README excepted; enable and stage the rule; close Claude; from an ordinary terminal show README passing, a protected edit failing with the learned reason, the same edit passing after the merge; same rule ID throughout. Run the Python 3.9 suite and ./check; report the commands, versions/revisions and the three outcomes; stop after this pass. About 12 lines]

## What I did

- I verified on Claude Code 2.1.337 in an isolated config dir (CLAUDE_CONFIG_DIR under /tmp, credentials linked, not copied) and a local HTTPS git upstream: `claude plugin list --json` gives installPath (versioned cache) or readFromFolder (local-folder marketplace). A fresh Claude session runs `<that>/bin/norma`, an ordinary shell has no `norma`, and a project-scope plugin shows as enabled only from the project root.
- I found that `claude plugin update` installs nothing at an unchanged version (the marketplace clone refreshed, the cache stayed old), so I bumped plugin.json to 0.2.0 (2b2f4cd).
- I added a regression: a commit that changes the rule and its files together is judged by the staged rule. It exposed a missing "this commit changes the policy" note when the commit disables the only rule. I fixed staged.py (263e70a).
- I rewrote the README section: a resolver from `claude plugin list --json`, a clone alternative, the authoritative-policy note, "run it once", and a hook installer that keeps an existing hook as pre-commit.before-norma and runs it first. Also an update step in Install. tests/test_staged_readme.py runs the README blocks literally (a60a2f4).
- I wrote e2e/upgrade-staged.sh and e2e/git-https.py (4c937f6) and ran them three times with haiku:
  - Run 1: Claude recorded a stated condition and folded the README exception into the rule text, so the README edit failed and the merge didn't release the rule. I fixed capture: `norma record` turns away a stated or missing condition when the text waits for an existing branch to merge, and the protocol now says the exception is its own record (37232f7).
  - Run 2: the branch condition was right and the merge released the rule, but the exception gate refused `migrations/legacy/README*` because glob segments yielded no words. I fixed intent._parts, with tests (17e2ac7).
  - Run 3: README edit exit 0, protected edit exit 1 with the learned reason, exit 0 after the merge, rule k-692d82 throughout.
- I saved the sanitized logs (aaebcd5). Python 3.9: 237 tests OK. ./check: All good.
- I did not touch the demo files or the video, and pushed nothing. The public branch is unchanged.

## Files changed

- solution/.claude-plugin/plugin.json, solution/norma/staged.py, lifecycle.py, service.py, hooks.py, intent.py
- solution/tests/test_staged.py, test_staged_readme.py (new), test_branch_hint.py (new), test_intent.py
- README.md, e2e/upgrade-staged.sh (new), e2e/git-https.py (new)
- eval/results/m8-install/run1.log, run2.log, run3.log
- this entry

## Where it stands

Pass done; stopped for review as asked. Only run 3 passed end to end (the other two exposed the two capture fixes). It is one haiku run, not a rate. Nothing is published, so real users on 7400703 get M8 only once 0.2.0 is pushed.
