# Python 3.9+ standard library as the only runtime

Claude Code ships as a native binary, so Node isn't guaranteed on the judges' machine. git is a stated prerequisite, and on macOS it comes with Command Line Tools, which include `python3` (3.9). Linux ships Python 3. So we write the plugin in Python ≥ 3.9 using only the standard library: no dependencies, no build step, no network.

**Considered options:** Node/TypeScript (runtime not guaranteed, build step), bash + jq (jq not guaranteed, fragile parsing), compiled binary (not "plain code").
