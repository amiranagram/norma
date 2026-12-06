# [TECH-008] Observable End Conditions and Watched Targets

**Date**: 2026-12-05

**Status**: Accepted

## Context

Temporary rules outlive their reason when nothing ends them, and rules that name files go stale when those files move.

## Decision

- **Conditions** end an item when they become true: `until_date`, `branch_merged`, `path_exists`, `path_absent`, or `stated` (the user says so). They are evaluated at session start, on each prompt while any active item has conditions, and after commands that run git or move files.
- **Targets** are the files an item names that exist at record time, kept with a short content hash. A move certain from git rename detection or identical content is followed. An ambiguous move or a missing file sends the item to `needs-review`, where it is neither delivered nor enforced until confirmed. A file that did not exist at record time is never watched.
- **Git** is optional and read-only: `rev-parse`, `ls-files`, `diff`, `merge-base`, `symbolic-ref`. Ids from the store pass git only after validation. Without git, branch conditions and rename detection go to review.
- **Notices:** each change is told once to each session that had the rule in context.

## Consequences

### Positive

- Temporary rules end without anyone remembering them.
- A rule never silently points at a file that is gone.

### Negative

- An ambiguous move needs the user's confirmation.
- Without git, fewer conditions can be evaluated.

## Enforcement

Tested by [`test_lifecycle.py`](../../tests/test_lifecycle.py), [`test_branch_hint.py`](../../tests/test_branch_hint.py) and [`test_review_exception.py`](../../tests/test_review_exception.py). See the [enforcement matrix](../ENFORCEMENT.md).

## References

- [TECH-003 Canonical Store and Generated Projections](TECH-003-canonical-store-and-generated-projections.md)
