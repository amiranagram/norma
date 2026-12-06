**Their words:** should the folder be named solution tho, is that a convention?

**What I did:** I explained that `solution/` is not a Claude Code convention. It comes from the hackathon template: `./check`, `try-plugin` and `CLAUDE.md` expect it. The usual layouts are the plugin at the repo root for a single-plugin repo, or `plugins/<name>/` in a marketplace repo. I grepped for references to `solution` and found them in `check`, `try-plugin`, `marketplace.json`, the README, `CLAUDE.md`, the docs, the e2e scripts and many tests. I recommended keeping the name until the hand-in, then renaming to `plugins/norma/` with a version bump.

**Files changed:** none (only this entry)

**Where it stands:** waiting for them: the decisions on cleanup scope, the refactor, `docs/` and the hand-in files are still open.
