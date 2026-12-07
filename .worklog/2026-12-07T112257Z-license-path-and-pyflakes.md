**Their words:** Keep 9d56aed intact. Make one append-only cleanup commit on local master.

- In LICENSE and solution/LICENSE, change the obsolete scope path from plugins/norma/ to solution/. Preserve the license terms, copyright, and starter-file notices.
- In tests/test_why.py, remove the unnecessary f-string prefix Pyflakes flagged. Preserve the string's contents.
- Include the pending work-log entries.

Run the exact static checks from CI, the test suite, and the original ./check. Verify that the only change under solution/ relative to 9d56aed is solution/LICENSE. Report the commit SHA and check results in chat. Leave the plugin version, branch names, remotes, and demo untouched.

**What I did:** In both LICENSE files I changed `plugins/norma/` to `solution/` in the two scope lines: the covered code, and the starting `plugin.json`. Nothing else in them changed, and the two files are still identical. In tests/test_why.py:249 I removed the `f` from `f"norma why $(cat x)"`; the string's contents are unchanged. Before committing, I ran the CI static steps on the working tree:
- Pyflakes 4.1.0 on Python 3.14 (`solution solution/bin/norma tests`): clean.
- ShellCheck on `solution/hooks/run.sh`: clean.
- Whitespace (`git diff --check` against the empty tree, excluding `.worklog`): clean.
- `claude plugin validate solution`: passed, with the existing bin/ and icon warnings.
- `claude plugin validate .`: passed.

The test suite passed on Python 3.9.25 and 3.14.10 (316 tests each). I'm committing this with the three pending work-log entries. After the commit I'll run the original `./check` and the whitespace step on HEAD, and confirm that solution/LICENSE is the only change under solution/ since 9d56aed. Those results go in chat.

**Files changed:** LICENSE, solution/LICENSE, tests/test_why.py, .worklog/2026-12-07T105851Z-clean-clone-verification.md, .worklog/2026-12-07T110740Z-why-solution-folder.md, .worklog/2026-12-07T112002Z-keep-solution-repeat-report.md, this entry.

**Where it stands:** committed locally on master on top of 9d56aed, not pushed. Plugin version (1.0.0), branches, remotes and demo are untouched.
