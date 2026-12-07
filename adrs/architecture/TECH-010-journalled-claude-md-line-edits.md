# [TECH-010] Journalled CLAUDE.md Line Edits

**Date**: 2026-12-07

**Status**: Accepted

## Context

A rule that replaced a person's `CLAUDE.md` line lives in that line ([TECH-003](TECH-003-canonical-store-and-generated-projections.md)), so every later lifecycle change ([TECH-008](TECH-008-observable-end-conditions-and-watched-targets.md)) must reach the line too: an ended rule's line goes, a moved target is renamed in it, and a rule awaiting review must not stay there as an instruction. Several of these can hit one file in a single pass, a run can stop between saving the store and editing the file, and a person may have edited the line in between.

## Decision

- Every change to a Norma line in `CLAUDE.md` (replace, remove, put back) is journalled in the undo log, with the item it follows and the status that item must have, before the store is saved. One function, [`settle_md_edits`](../../solution/norma/service.py), then applies unsettled entries in order, each against the file as the previous one left it, and marks each settled once.
- The same function runs before each new change is planned, so an interrupted run is finished by the next session; an entry whose item has moved on is dropped.
- An edit applies only to the exact line it planned from. Norma keeps a hash of each line it writes; a line edited by hand since is kept as it is and reported once, never overwritten.
- A rule awaiting review leaves `CLAUDE.md`, and its place is kept in the store. Confirming it puts it back there, or delivers it from a rule file if that place is gone.
- Only adds and retirements are undone; a rename or review follows its item's status.

## Consequences

### Positive

- The store and the file cannot drift: a crash leaves a journal entry the next session completes.
- Unrelated human text is never rewritten; at most one line per change is touched.

### Negative

- The undo log is also the edit journal, so it must not be deleted while an entry is unsettled.
- A rule under review is absent from `CLAUDE.md` until someone confirms or forgets it.

## Enforcement

Tested by [`test_md_lifecycle.py`](../../tests/test_md_lifecycle.py) and [`test_md_repair.py`](../../tests/test_md_repair.py). See the [enforcement matrix](../ENFORCEMENT.md).

## References

- [TECH-003 Canonical Store and Generated Projections](TECH-003-canonical-store-and-generated-projections.md)
- [TECH-004 Secret-Checked Write Path and Fail-Open Hooks](TECH-004-secret-checked-write-path-and-fail-open-hooks.md)
- [TECH-008 Observable End Conditions and Watched Targets](TECH-008-observable-end-conditions-and-watched-targets.md)
- Considered: computing each edit from the file as read at planning time (two edits to one file overwrite each other); marking a line under review in place (it would still read as an instruction).
