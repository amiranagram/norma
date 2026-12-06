# [TECH-003] Canonical Store and Generated Projections

**Date**: 2026-12-05

**Status**: Accepted

## Context

Claude Code loads `CLAUDE.md` and `.claude/rules/*.md` natively, with `paths:` frontmatter for path scoping. Task- and command-scoped knowledge has no native loader. Knowledge also needs provenance, conditions and history that instruction files cannot hold.

## Decision

`.norma/knowledge.json` is the single canonical store. It is committed and holds every item with its rationale, provenance, scope, conditions, targets and revisions.

What Claude reads is generated from it:

- **Projections:** `.claude/rules/norma/*.md`, global or path-scoped, loaded natively. Each file carries a hash of its body; a hand edit is kept and reported, never overwritten unless `norma reconcile --force`.
- **CLAUDE.md lines:** a rule that supersedes a person's line replaces that one line in place.
- **Injections:** task-scoped, command-scoped and `needs-review` items reach Claude only through hooks, at the moment their scope matches.

Operational state (session ledgers, attempt counters, the undo log, the lock) lives in git-ignored `.norma/local/`.

## Consequences

### Positive

- Path-scoped rules load natively, with no hook cost.
- Projections can always be regenerated, so an interrupted change is repaired by the next reconcile.

### Negative

- Two representations must stay in step.
- Editing a person's `CLAUDE.md` needs concurrency checks and line-level undo.

## Enforcement

Tested by [`test_store_and_projections.py`](../../tests/test_store_and_projections.py), [`test_claude_md.py`](../../tests/test_claude_md.py) and [`test_md_repair.py`](../../tests/test_md_repair.py). See the [enforcement matrix](../ENFORCEMENT.md).

## References

- [TECH-004 Secret-Checked Write Path and Fail-Open Hooks](TECH-004-secret-checked-write-path-and-fail-open-hooks.md)
- Considered: everything in `CLAUDE.md` (no scoping, unbounded growth); the store inside rule-file frontmatter (split between native and hook-only items).
