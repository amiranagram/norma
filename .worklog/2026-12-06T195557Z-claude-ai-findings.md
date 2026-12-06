**Their words:**

(none since the last entry; the helper agent I started finished its docs check)

**What I did:**

- I relayed the helper agent's findings. It read the official docs; I did not verify them myself.
- What it reported:
  - claude.ai chat loads a plugin's skills and remote connectors, but not hooks or local MCP servers.
  - claude.ai and Cowork refuse to install a plugin with a top-level `bin/`.
  - The docs say Claude Code on the web runs the same hook events and gives a VM with Bash and Python 3.
  - The docs say CLAUDE_ENV_FILE is applied to each Bash command.
- What I concluded:
  - In claude.ai chat, Norma can now be installed, but it would do nothing there.
  - The move still matters, because anything that installs through claude.ai (account or org sync, Cowork) refuses a top-level `bin/`.

**Files changed:** none.

**Where it stands:** Waiting for them. The bin→scripts change is still uncommitted, and they need to decide what to do about chat support.
