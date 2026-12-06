**Their words:**

i don't want a release workflow that's gonna do nothing. can it be tied to version bump somehow

**What I did:**

- I answered yes: use a `paths` filter on `plugins/norma/.claude-plugin/plugin.json`, so the workflow starts only when that file changes on the default branch.
- I explained that a guard step still compares the version with the previous commit, because other edits to `plugin.json` (such as the description) also trigger the workflow.
- I made no changes.

**Files changed:** none.

**Where it stands:** Waiting for approval of the four workflows and for the branch-name decision.
