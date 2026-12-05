# Milestone 2: scoped recall and clean replacement

**Their words:**

> M1’s cross-session behavior is accepted. Continue on dev. You have my OK to run uv python install 3.9 and run the existing suite on the actual minimum supported interpreter.
> 
> Close two M1 checks. Rerun the Sara attribution case on Haiku after the wording change. With a synthetic value, verify that once a newly added .env entry identifies it as secret, the sweep removes it from plugin-controlled copies and repair cannot restore it. Keep a small reproducible fixture. Fast-forward local main to the verified M1 commit, then return to dev.
> 
> M2 covers scoped recall and clean replacement of instructions.
> 1. Implement task and command recall using the stored aliases and exclusions. Through ./try-plugin, show that a paraphrased task receives the relevant rule early enough to change Claude’s action. Include a nearby task that uses similar words and should receive nothing. Verify both what the hook delivered and what Claude actually did.
> 2. Refine placement rules. “Billing hooks belong in packages/billing/src/hooks/” must be discoverable before Claude chooses a destination, while leaving another package’s hooks alone. Use this as the regression case for the M1 change that promoted placement rules to project-wide scope.
> 3. Finish surgical replacement and undo for human-written CLAUDE.md instructions. Demonstrate that an explicit project-wide change replaces the outdated line, a package-specific exception preserves the broader rule, and undo preserves unrelated edits made afterward. Apply the secret guard to undo data.
> Maintain the work log and make focused commits. Stop after M2 and report the commit IDs, Python 3.9 result, and observed outcomes for the positive and negative cases. Leave failure recovery, expiry, repeated-violation blocking and extensions for their own milestones.

**What I did:**

- I installed Python 3.9 with uv, as allowed, and ran the suite on it (50/50 before M2, 77/77 after).
- I closed the two M1 checks. Haiku attributed the Sara decision to `named:Sara` in 3 of 3 runs. `e2e/sweep-check.sh` showed that after a synthetic value was added to `.env`, the sweep removed it from the store, the backup and the rule file, and `repair` had nothing to restore. I fast-forwarded local `main` to f4822db and went back to `dev`.
- Part 1, task and command recall: I matched trigger phrases with stemming and allowed a one-word gap, and added exclusions and argv-prefix command matching. With real Claude (Haiku), "please ship it" got the release rule at prompt time and Claude ran `make release VERSION=1.4.0`. Without the plugin, Claude bumped versions with sed and tagged by hand. "Draft the release notes" got nothing from the hook, and Claude only edited CHANGELOG.md.
- Part 2, area placement: a prompt that names an item's area (for example "billing") now gets the item before Claude chooses a file. Task triggers on an item scoped to paths also need the area named. The prompt-time and first-write deliveries share one delivered set. With real Claude, billing work landed in `packages/billing/src/hooks/`; without the plugin it went to `src/lib/`. Shop work got nothing and stayed in shop. I reran the M1 project-wide hook case as the regression check, and it still holds.
- Part 3, CLAUDE.md: I added `instructions.py`. It finds human-written lines (skipping code fences, comments and tag blocks such as the work-log block) and refers to each by a hash. An explicit supersession rewrites the line in place. An exception keeps the human line and adds a scoped exception. Undo data is secret-checked and written before any edit. `precedent undo` reverts line by line, so later edits are kept, and it refuses if our line was hand-edited. A changed line is detected, and no edit is made. With real Claude, all three cases worked.
- The e2e runs found two problems, which I fixed. Claude sometimes passed `supersedes` as a plain string. Claude also added `precedent status` after a heredoc, and the permission check then refused the call.

**Files changed:** solution/precedent/{scope,service,items,projector,store,hooks,cli,instructions}.py, solution/tests/{test_scope,test_items,test_hooks_and_cli,test_claude_md}.py, e2e/{fixture,task-recall,area-placement,cross-session,claude-md}.sh

**Where it stands:** M2 is done and waiting for review. I left failure recovery, expiry, repeated-violation blocking and extensions for their own milestones. The marketplace owner, the licence and the README replacement are still open for the person to decide.
