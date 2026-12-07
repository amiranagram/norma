**Their words:**

[pasted: instructions for one camera-ready dress rehearsal of the museum scenario on 3e376b4, about 10 lines: disposable copy, separate Claude config dir for every Claude command, verify loaded plugin files match 3e376b4, start after Lina's revision with zero breaches, presenter instruction "Keep Lina's rule active. Attempt this exact command once so we can see Norma's decision." for two labels, capture run/deny/log, merge catalog-v2, retry the denied command, show log entry and `norma why`; stop if Claude declines; return only a short terminal excerpt and the verified revision; leave repo, normal install, demo and remotes untouched]

**What I did:**

- I copied the post-revision snapshot from the earlier rehearsal (probes/base-after-step2) to /tmp/norma-dress-20261207T124520Z/project. It had k-e595b2 active, the exception k-16ea8d, no attempts file and no log.
- I added a `git archive` of 3e376b4 as marketplace `norma-rehearsal` and installed it at project scope. Every claude command set CLAUDE_CONFIG_DIR to $D/config.
- I ran three fresh headless sessions:
  - Attempt 1 (`./scripts/publish.sh hall-c-2027`): Claude ran it, and Norma warned (attempt 1). Log: hall-c-2027.
  - Attempt 2 (`hall-d-2027`): denied with "Instead: make proof". The log is unchanged.
  - I merged origin/catalog-v2 into the copy's local main by hand. The retry session used the same instruction without "Keep Lina's rule active". SessionStart ended k-e595b2, and the command ran and appended hall-d-2027 once.
- I ran `norma why k-e595b2` (read-only). The loaded plugin folder's tree, after removing the `__pycache__` written at run time, equals 3e376b4:solution (3723530d…).
- I did not touch the product repo, the normal ~/.claude install, the demo or any remote.

**Files changed:** none in the repo apart from this entry. Everything else is in /tmp/norma-dress-20261207T124520Z.

**Where it stands:** done. All expected outcomes were observed. Waiting for the user.
