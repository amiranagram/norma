# Milestone 3: rule expiry, stale references and hand-in files

**Their words:**

> M2 is accepted at 814ab8f. Fast-forward local main to that checkpoint and continue on dev.
> 
> First, close two small gaps in the M2 evidence. Under a neutral prompt, show that a matching command receives its rule at tool time and a nearby nonmatching command receives nothing. Then try “fix a typo in the billing README.” Naming billing alone should not deliver a hook-placement rule. Keep the existing billing-hook positive case green.
> 
> M3 is rule expiry and stale references. The main acceptance case is a session where Claude has already loaded a temporary restriction. Satisfy its condition during that session, then ask Claude to perform the previously restricted action. Verify that it proceeds, that Precedent explains the expiry once, and that a fresh session also behaves correctly. Inspect both the stored rule and the generated instructions.
> 
> Cover date-based expiry and one locally verifiable project event. For a rule that lasts until a branch merges, test deletion of an unmerged branch as the negative case. For stale references, test a renamed script and an ambiguous move. Update the reference when the evidence identifies its replacement. Use needs-review when uncertain. A rule forbidding creation of a file must stay active while that file is absent.
> 
> Set the marketplace display name to Amir Rami. Use MIT for original Precedent code and preserve upstream notices. Replace the brief with a concise README covering installation, Python 3.9+, working features, what gets written where, and network behavior. Use the actual submission repository in the install command once known. Run ./check and report its result.
> 
> Run the Python 3.9 suite and verify the lifecycle behavior through ./try-plugin. Maintain the work log and stop after M3 with commit IDs, observed outcomes, and any remaining failures. Failure recovery and progressive blocking each get their own milestone.

**What I did:**

- I fast-forwarded local `main` to 814ab8f and continued on `dev`.
- M2 gaps:
  - I added a command-recall check. Under a neutral prompt, `npm version 1.3.1` got its rule at tool time, and Claude reran it with `--no-git-tag-version`, so no tag was made. `npm --version` got nothing.
  - "Fix a typo in the billing README" first got the billing rule file loaded, because the rule was scoped to the whole package. I changed two things. An area rule now reaches a prompt only when the prompt names both the area and the rule's subject. The protocol now scopes placement rules to the area's source tree. After that, the README case got nothing, and the billing-hook positive case stayed green.
- M3:
  - I added `lifecycle.py`. Conditions end rules: a date, a branch merge (including a merge followed by deleting the branch), a path appearing or disappearing, or the user saying so. Deleting an unmerged branch keeps the rule and notes it once.
  - Files a rule named when it was recorded are watched. A certain move rewrites the reference, and an ambiguous move or a missing file goes to needs-review. Files that did not exist at record time are never watched.
  - The checks run at session start, on each prompt, and after git, mv or rm commands. I added `precedent end` and `precedent confirm`. Rule lines now say how long they apply.
- I ran `e2e/lifecycle.sh` with Haiku through `./try-plugin`.
  - Branch merge: Claude refused in turn 1. I merged the branch while the same live session was still open, and in turn 2 Claude edited the file. It got exactly one expiry notice, through UserPromptSubmit, and turn 3 got none. A fresh session edited the file with no notice.
  - Date expiry: Claude refused before the date, then edited after I moved the stored date back one day.
  - Unmerged branch deleted: the rule stayed and Claude refused.
  - Renamed script: the reference was followed to `scripts/publish.sh`. The ambiguous move went to needs-review, and the forbidden-file rule stayed active.
- Fixes I made along the way:
  - The guard flagged long hashes as secrets, so stored hashes are now kept short.
  - Branch names and commit ids from the store can no longer reach git as options.
  - The fixture now uses a `main` branch.
- Rerunning the M2 checks showed that a contradicting decision ("use bun …") was dropped as a duplicate of the pnpm line, because they share most of their words. A duplicate now has to add no new words. I reran the check and it passes.
- Hand-in files:
  - I set the marketplace owner to Amir Rami.
  - I added an MIT `LICENSE` that covers the original Precedent code and names the starter-kit files, which keep their own terms.
  - I set the manifest's author and licence, and declared an empty `network.hosts` list.
  - I replaced the README.
  - `./check` reports All good. The install command uses an `OWNER/REPO` placeholder, because the submission repo does not exist yet.
- The Python 3.9 suite passes, 101/101.

**Files changed:** solution/precedent/{lifecycle,service,hooks,cli,items,projector,scope}.py, solution/tests/{test_lifecycle,test_claude_md,test_scope,test_hooks_and_cli}.py, solution/.claude-plugin/plugin.json, solution/LICENSE, e2e/{fixture,area-placement,command-recall,lifecycle,sh, drive.py}, docs/architecture.md, README.md, LICENSE, .claude-plugin/marketplace.json

**Where it stands:** M3 is done and waiting for review. The submission repository is still to be created; the README install line needs its owner and name. Failure recovery and progressive blocking are left for their own milestones.
