# One canonical store; native files are generated Projections

The canonical store is `.precedent/knowledge.json`. It is committed and holds the durable items with their rationale and provenance. What Claude reads comes from generated Projections:
- `.claude/rules/precedent/*.md`, global or with `paths:`, which Claude Code loads natively;
- surgical replacements of superseded human lines in `CLAUDE.md`.

Task, operation and needs-review items are delivered only by hook Injection, so they never load out of scope. Operational state (ledgers, counters, journal, undo) lives in git-ignored `.precedent/local/`.

**Considered options:**
- Everything in `CLAUDE.md`: no scoping, unbounded growth.
- The canonical store inside rule-file frontmatter: it would be split across native and hook-only items.
