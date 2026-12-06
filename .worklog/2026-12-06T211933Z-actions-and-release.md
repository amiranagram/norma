**Their words:**

It should release from master like remotely and we should sync our env. This is better. And what I want. Also check my /release command in prizren.media project, i want that here as well, to work with claude and pi.

**What I did:**

- Synced the local env: I renamed local `main` to `master`, fast-forwarded it to `norma/master` (it was fully contained) and set it to track `norma/master`. Remotes are unchanged. `dev` is 6 commits ahead of `norma/master`, unpushed.
- I read the release skill and pi prompt in prizren.media and adapted them here.
- Release skill: `.ai/skills/release/SKILL.md`, symlinked as `.claude/skills/release` and `.pi/skills/release`, plus `.pi/prompts/release.md`. The skill audits, writes notes, previews and asks for confirmation, then starts the Release workflow with `gh workflow run`.
- Workflows:
  - `tests.yml`: Python 3.9 and 3.14 on Ubuntu, and 3.14 on macOS. No 3.9 build exists for Apple silicon.
  - `static.yml`: Pyflakes 4.1.0, ShellCheck on `run.sh`, a whitespace check that excludes `.worklog/`, and `claude plugin validate` for the plugin and the marketplace.
  - `release.yml`: manual, from `master`. It checks that the target SHA is still `master` and that Tests and Static passed for it, computes the version from tags, bumps `plugin.json`, commits, and creates the tag and the release.
- Fixes during testing:
  - The whitespace check flagged old worklog entries, which must not be edited, so I excluded `.worklog/`.
  - A no-tag `patch` release would have set `plugin.json` from 1.0.0 down to 0.0.1, so I added a guard against going below the current version.
- Checks:
  - actionlint and ShellCheck pass (installed in a temporary venv, then removed).
  - I ran the version logic against nine scenario repos and every result was right.
  - `claude plugin validate` was confirmed to work without login.
  - Tests and `./check` pass.
- I added PROCESS-003 (CI and releases), superseding PROCESS-002, and updated the process index, ENFORCEMENT.md, rules.yml and AGENTS.md.
- Unintended entry: to confirm Claude Code finds the symlinked skill, I ran `claude -p "/release"` headless. That session found the skill, but also wrote its own worklog entry, `.worklog/2026-12-06T211810Z-release-no-argument.md`. I did not open or delete it, because the log rules forbid that. The decision is theirs.
- I have not run the workflows on GitHub, because nothing is pushed.

**Files changed:** .github/workflows/tests.yml, .github/workflows/static.yml, .github/workflows/release.yml, .ai/skills/release/SKILL.md, .claude/skills/release (symlink), .pi/skills/release (symlink), .pi/prompts/release.md, adrs/process/PROCESS-003-ci-and-releases.md, adrs/process/PROCESS-002-tests-and-release.md, adrs/process/README.md, adrs/ENFORCEMENT.md, adrs/rules.yml, AGENTS.md

**Where it stands:** Done locally, not committed or pushed. Waiting for them to review, say what to do with the stray headless entry, and decide when to merge `dev` into `master` and push.
