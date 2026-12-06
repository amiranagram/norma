**Their words:**

bro this is bs, why can't i have a release workflow only that just bumps the version. it's then recognized as claude as a new version and that's our rlease.

**What I did:**

- I agreed and changed the plan to three workflows:
  - `tests`;
  - `static`;
  - a manual `release` (workflow_dispatch) that takes patch, minor or major, bumps `plugin.json`, commits, tags `vX.Y.Z` and creates a GitHub release.
- I dropped `version.yml` and the push-triggered release.
- I asked one question: which branch to use, since the GitHub default branch is `master` and the local one is `main`.
- I made no changes.

**Files changed:** none.

**Where it stands:** Waiting for the branch answer before writing the workflows.
