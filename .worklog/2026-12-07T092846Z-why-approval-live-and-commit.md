**Their words:**

[pasted: request to finish the uncommitted `norma why <id>` feature on 2e6edb0: check how PreToolUse handles a plain `norma why <valid-id>`; give that exact lookup the same automatic approval as `norma status`, also when the user says "no file writes"; keep the checks for malformed or compound commands; add one sentence to the session instructions telling Claude to use `why` for questions about a rule by id; test the hook on an ordinary turn and a no-writes turn; in a fresh Claude session with a retired rule, ask "Why did rule <id> end? Don't change any files." and check that Claude runs `norma why`, gives the recorded reason and changes none of Norma's project files; run the full suite and ./check; commit the feature, tests, README change and pending work-log entries locally; report the commit and the live result; stop before pushing. About 10 lines]

**What I did:**

- I found that `why` was not in `ALLOWED_SUBCOMMANDS`, so `norma why <id>` got Claude Code's normal permission prompt.
- I added `why` to that list in `hooks.py`. A new `_allowed` check approves it only with exactly one well-formed `k-` id and no heredoc. `why` is not in `MUTATING`, so the deny on no-writes turns leaves it alone.
- Malformed and compound forms (no id, a bad id, two ids, `;`, `&&`, `|`, `$(...)`, `cd` elsewhere) are still not approved.
- I added one sentence to the session instructions (`PROTOCOL`): run `norma why <id>` for a question about a rule by id; it only reads.
- I added 4 tests to `tests/test_why.py` that run the real hook binary. They cover an ordinary turn, a "Don't change any files" turn (`why` and `status` allowed, `end` denied, project unchanged), the malformed and compound forms, and the instruction sentence.
- Full suite: 301 tests OK on Python 3.14 and 3.9. ./check: no FAIL; 1 WARN for work-log entries not yet committed, which this commit adds.
- Live check: I started a fresh `claude -p` session (plugin via `--plugin-dir`, project settings only) in a scratchpad project whose rule k-1265af had ended when the migration branch was merged.
- Claude made one tool call, `norma why k-1265af`, approved without a prompt (no permission denials). It answered with the recorded reason ("branch migration was merged into main") and its exception k-a6ab1c, and said it changed no files.
- File hashes taken before launch and after exit, session start included, were identical.
- I committed everything locally in one commit, this entry included. I did not push.

**Files changed:** plugins/norma/norma/hooks.py, plugins/norma/norma/explain.py, plugins/norma/norma/cli.py, tests/test_why.py, README.md, .worklog/2026-12-07T090531Z-deleted-branch-and-one-off-cue.md, .worklog/2026-12-07T092105Z-norma-why.md, this entry

**Where it stands:** Done and committed locally. Not pushed, as asked.
