**Their words:** evaluate the project structure and project files. some of the files shouln't be in git at all. only files for distrubution/prod

**What I did:** I listed every tracked and untracked file with sizes, read `.gitignore`, `./check`, the marketplace and plugin manifests, and looked for README/docs references to the dev folders. I found that `eval/` run results are 9.7 MB of the ~10.7 MB tracked, that `solution/tests/` ships inside the installed plugin, that `e2e/`, `demo/` and `docs/review-m7.md` are dev-only, and that `.gitignore` is minimal. I proposed untracking `eval/`, `e2e/`, `demo/` and `docs/review-m7.md`, moving the tests out of `solution/`, extending `.gitignore` and fixing the README/architecture references. I kept the hand-in files (`.worklog/`, `CLAUDE.md`, `check`), which `./check` requires. I changed nothing.

**Files changed:** none (only this entry)

**Where it stands:** waiting for them: whether to keep `docs/` and the hand-in process files before I apply the cleanup.
