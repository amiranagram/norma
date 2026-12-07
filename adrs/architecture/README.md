# Architecture Decisions

Open only the decisions relevant to the change.

| ADR | Status | Scope |
| --- | --- | --- |
| [TECH-001](TECH-001-python-standard-library-runtime.md) | Accepted | Python 3.9+ standard library only: no dependencies, build step or network. |
| [TECH-002](TECH-002-working-session-is-the-extractor.md) | Accepted | The Claude session doing the work judges and records knowledge; Norma calls no model. |
| [TECH-003](TECH-003-canonical-store-and-generated-projections.md) | Accepted | One committed store; rule files and CLAUDE.md lines are generated from it. |
| [TECH-004](TECH-004-secret-checked-write-path-and-fail-open-hooks.md) | Accepted | Every stored byte passes one secret-checked writer; hooks fail open. |
| [TECH-005](TECH-005-progressive-deterministic-enforcement.md) | Accepted | Guards remind on the first violation and block from the second; only user rules guard. |
| [TECH-006](TECH-006-lessons-from-verified-recoveries.md) | Accepted | Lessons come only from a verified recovery; repeated failures leave an advisory. |
| [TECH-007](TECH-007-exceptions-need-the-users-words.md) | Accepted | A narrower rule is an exception only when the user's own words limit it. |
| [TECH-008](TECH-008-observable-end-conditions-and-watched-targets.md) | Accepted | Rules end on observable conditions; moved targets are followed only on certain evidence. |
| [TECH-009](TECH-009-read-only-staged-commit-check.md) | Accepted | `norma check --staged` reads the policy from the index and writes nothing. |
| [TECH-010](TECH-010-journalled-claude-md-line-edits.md) | Accepted | Every change to a Norma line in CLAUDE.md is journalled, composed per file, and finished after an interruption. |
