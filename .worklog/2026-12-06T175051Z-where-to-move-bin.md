**Their words:** Move it where?

**What I did:** I checked why the CLI sits in `bin/`: Claude Code puts a plugin's `bin/` on the Bash PATH, which is what lets Claude call a bare `norma`. I also checked the existing `CLAUDE_ENV_FILE` write at session start and every reference to `bin/norma` (run.sh, the README lookup and pre-commit scripts, TECH-001, ENFORCEMENT). I proposed `scripts/norma`, keeping bare `norma` working by adding that folder to PATH through the same env file, so the protocol and command matching stay unchanged. I raised one doubt to settle first: whether claude.ai runs Norma's hooks at all. I changed nothing.

**Files changed:** none (only this entry)

**Where it stands:** waiting for their decision.
