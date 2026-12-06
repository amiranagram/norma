**Their words:**
ok project is now ready for distribution. logic wise. there's a lot of slop that we need to fix. go over it again. and let me know what can we remove.

btw we need to reset version to 0.1.0 or 1.0.0

**What I did:** I re-surveyed the repo, which had moved to 0.3.1 since my last look, and listed every tracked file. I ran pyflakes and some AST checks over `solution/norma` and the tests. I grepped for milestone/eval references in code comments, the legacy ledger code, function-local imports and very long lines, and I ran `claude plugin validate solution`. One Bash call was refused by the auto-mode classifier; it included reading two worklog entries from another session, so I left the earlier entries unread. I set the plugin version to 1.0.0 in `solution/.claude-plugin/plugin.json`. I chose 1.0.0 over 0.1.0 because the README records that 0.1.0 was already published (commit 7400703), and existing installs only update when the version changes. The unit tests still pass (272 OK), and validation passes with one warning: claude.ai refuses plugins with files in `bin/`. I reported a list of what to remove and the code slop I found. Apart from the version, I changed nothing and did not commit.

**Files changed:** solution/.claude-plugin/plugin.json

**Where it stands:** waiting for them: approval of the removal list and the code cleanup, and a decision on the `bin/` warning.
