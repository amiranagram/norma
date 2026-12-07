# [TECH-006] Lessons From Verified Recoveries

**Date**: 2026-12-05

**Status**: Accepted

## Context

A failed command says something about the project only when it was not transient and a different command then worked. Learning from failure output alone produces wrong rules and stores text that may hold secrets.

## Decision

- **Journal:** a failed task command is kept per session as metadata only: the task step, its task words, its area and the exit code. A command holding a secret is replaced by a placeholder. A failure counts against a step only when the evidence names that step: the command line's exit when it is the step's own (nothing follows it, and any `cd` before it leads to an existing directory), or a unittest or pytest step's own report. A chain-wide exit or Claude Code's hidden-failure flag alone names no step.
- **Lesson:** a lesson cue arises only when a different command then succeeds for the same task in a compatible area. Success is the step's own exit status; a unittest or pytest step also needs the runner's own report of tests that ran and passed, so a run of zero tests or only skipped tests proves nothing, with or without leading variable assignments. Under `| tail`, where the exit status is tail's, that report alone decides. The same command succeeding again is a transient failure and teaches nothing.
- **Recording:** Claude judges the cue and records the lesson with `"speaker": "observed"`; the failed and working command lines are kept as evidence.
- **Advisory:** two verified failures of the same procedure in the same scope, with no recovery, create one advisory, delivered before the next run. It is evidence, never a guard, and a later recovery replaces it.
- Output is read to classify a failure and is never stored.

## Consequences

### Positive

- Every lesson rests on an observed fix.
- Nothing from command output reaches disk.

### Negative

- Ambiguous outcomes (pipes, background jobs, masked exits) teach nothing.
- A failure with no recovery never becomes a rule.

## Enforcement

Tested by [`test_failures.py`](../../tests/test_failures.py) and [`test_advisory.py`](../../tests/test_advisory.py). See the [enforcement matrix](../ENFORCEMENT.md).

## References

- [TECH-004 Secret-Checked Write Path and Fail-Open Hooks](TECH-004-secret-checked-write-path-and-fail-open-hooks.md)
- [TECH-005 Progressive Deterministic Enforcement](TECH-005-progressive-deterministic-enforcement.md)
