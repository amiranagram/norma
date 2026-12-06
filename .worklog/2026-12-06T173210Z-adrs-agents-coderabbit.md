**Their words:** ok implement. actions later. product, do we need it? make sure to to use writing-for-agents skill from ~/.pi

**What I did:** I read the writing-for-agents skill (`~/.pi/agent/skills/writing-for-agents`) and applied it: short pointers, positive phrasing, one source of truth, nothing copied that the repo already shows. I answered that a product category is not needed, because the README owns product behaviour. I backed up `docs/` to `~/Projects/precedent-archive/docs/` and removed it from git. I wrote `adrs/`:
- a README, TEMPLATE, ENFORCEMENT matrix and `rules.yml`;
- `architecture/` with TECH-001 to 009 (the four old decisions rewritten, plus five the code already makes);
- `process/` with PROCESS-001 and 002.

Before writing each claim I checked it against the code. That caught one wrong claim in TECH-007: without a transcript the exception check is skipped, not refused. I corrected it, and TECH-004 notes the one write outside `store.persist` (`CLAUDE_ENV_FILE`). I added `AGENTS.md` (layout, code rules, commands, a pointer to the ADRs, and the domain terms from the old glossary), reduced the project section of `CLAUDE.md` to `@AGENTS.md` (work-log block unchanged), and added `.coderabbit.yaml`, `.editorconfig` and `.gitattributes`. I updated the README and both LICENSE files. Checks: ADR files, indexes, `rules.yml` and the enforcement matrix agree (11 each); no broken links; no mentions of other projects or development history; YAML parses; tests OK; `./check` has no FAIL (one WARN for uncommitted worklog entries). GitHub Actions are left for later, as they asked. Not committed.

**Files changed:** removed docs/; added adrs/ (16 files), AGENTS.md, .coderabbit.yaml, .editorconfig, .gitattributes; edited CLAUDE.md, README.md, LICENSE, plugins/norma/LICENSE

**Where it stands:** done, not committed; waiting for their review.
