**Their words:**

Let's do GitHub actions now. Tell me first, what should we test. Look at my other projects. i usually like a tests and a static workflow and more if project requires it.

**What I did:**

- I read the tests and static workflows of two of their other projects to learn the house style. The style is: separate `tests` and `static` workflows, triggered on pull_request and on push to the main branch, with concurrency cancel, `permissions: contents: read`, a timeout and named steps.
- I checked that the test suite is runner-safe. It sets its own git identity and initial branch, and uses a fake `claude`.
- I proposed:
  - a Tests workflow: a Python 3.9 / 3.14 × Ubuntu / macOS matrix;
  - a Static workflow: pyflakes, shellcheck, and `claude plugin validate` on the plugin and the marketplace;
  - an optional Version workflow: fail a PR that changes the plugin without bumping its version.
- I made no changes.

**Files changed:** none.

**Where it stands:** Waiting for their approval of the proposal.
