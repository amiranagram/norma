**Their words:**

Next, I want to deslopify main readme. Analyze and propose changes. It needs to have a simple cadence. One paragraph introduction. Installation, usage, contribution, license, what else?

**What I did:**

- I read README.md, the two manifests, LICENSE and the git remotes, and checked which tests depend on the README. `tests/test_staged_readme.py` runs the two shell blocks of the staged-check section literally and finds them by the section headings.
- I found three factual problems:
  - The privacy paragraph promises cleanup of fingerprints left by earlier builds. That code was removed in the last cleanup, so it is a legacy claim and no longer true.
  - The install command uses a `--marketplace` flag; the usual form is `marketplace add` followed by `install norma@norma`.
  - The "How it works" path is fine, but the section repeats the ADRs.
- I proposed a new outline: intro, Requirements, Installation, Usage, Checking commits, Data and privacy, Contributing, License. I listed what moves, shrinks or goes.
- I made no changes.

**Files changed:** none.

**Where it stands:** Waiting for their approval of the proposal.
