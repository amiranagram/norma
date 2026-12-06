**Their words:**

Ok let's keep them.

**What I did:**

- I kept `check`, `try-plugin` and the work-log setup.
- I checked the install, update and uninstall syntax with `claude plugin --help`. The old `--marketplace` flag does not exist; it is now `marketplace add` and then `install norma@norma`.
- I rewrote README.md to the outline: intro, Requirements, Installation, Usage (five bullets and a command table), Checking commits, Data and privacy, Contributing, License.
- I removed the legacy fingerprint sentence, the advisory section (folded into one bullet), the "How it works" section and the repetition.
- I kept the two shell blocks verbatim, except that the hook comment now names the new section heading.
- I updated `tests/test_staged_readme.py` to the new headings.
- Tests pass on Python 3.14 and 3.9, pyflakes is clean, `./check` reports no FAIL and `git diff --check` is clean.
- The README is 137 lines, not the 60–70 I estimated, because the two shell blocks alone take about 45 lines.

**Files changed:** README.md, tests/test_staged_readme.py

**Where it stands:** Done, not committed. Waiting for their review.
