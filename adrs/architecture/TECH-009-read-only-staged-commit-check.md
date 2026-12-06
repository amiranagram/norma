# [TECH-009] Read-Only Staged Commit Check

**Date**: 2026-12-06

**Status**: Accepted

## Context

A file restriction should also hold for commits made outside Claude. A check that runs in any terminal or as a pre-commit hook must be trustworthy: it cannot depend on the working tree, and it cannot change anything.

## Decision

`norma check --staged` ([`staged.py`](../../plugins/norma/norma/staged.py)):

- Reads the policy from `.norma/knowledge.json` in the index, so an unstaged edit cannot change a verdict. A commit that changes a rule together with its files is judged by the staged rule, and the report says the policy changed.
- Checks only rules the user enabled with `norma enable-check`, and only user-stated path restrictions.
- Imports nothing that writes, never builds the application service, and runs only reading git commands with `GIT_OPTIONAL_LOCKS=0`.
- Evaluates expiry in memory, so a merged branch releases its restriction even while Claude is closed.
- Exits 0 (nothing breaks a checked rule), 1 (a violation) or 2 (the check could not run).

## Consequences

### Positive

- Safe to run from a pre-commit hook on any machine with the plugin installed.
- Verdicts are reproducible from the index alone.

### Negative

- Enabling has no effect until the store is staged.
- Command restrictions and observed lessons stay Claude-side only.

## Enforcement

Tested by [`test_staged.py`](../../tests/test_staged.py), [`test_staged_readme.py`](../../tests/test_staged_readme.py) and [`test_policy_capture.py`](../../tests/test_policy_capture.py). See the [enforcement matrix](../ENFORCEMENT.md).

## References

- [TECH-008 Observable End Conditions and Watched Targets](TECH-008-observable-end-conditions-and-watched-targets.md)
