# [TECH-005] Progressive Deterministic Enforcement

**Date**: 2026-12-06

**Status**: Accepted

## Context

A reminder that keeps being ignored is noise, but blocking a rule on first sight punishes rules that were never broken. Enforcement decisions must also be reproducible, so they cannot depend on a model's judgement.

## Decision

- **Who can guard:** an item carries a guard (forbidden commands or protected paths, plus the permitted alternative) only when the user stated it or confirmed it. Observed lessons stay advisory until confirmed.
- **Matching:** [`enforce.py`](../../plugins/norma/norma/enforce.py) normalises a tool call into an Action and matches it deterministically. Active exceptions are subtracted first.
- **Escalation:** the first distinct violation runs, with the rule as a reminder. The second distinct violation, in any session, escalates: a revision sets the guard to block, and later attempts get a `PreToolUse` deny with the rule, reason, who set it and the alternative. `norma enforce` escalates at once.
- **Distinct attempts:** counted per item, normalised action and prompt. Repeated hook events and attempts already blocked are not counted. Counters are hashed and local; the escalation is recorded on the item.

## Consequences

### Positive

- A rule blocks only after it is demonstrably broken, or when the user asks.
- The same action always gets the same decision.

### Negative

- The first violation always runs.
- Bash parsing is best effort; edit tools are matched exactly.

## Enforcement

Tested by [`test_guards.py`](../../tests/test_guards.py) and [`test_review_exception.py`](../../tests/test_review_exception.py). See the [enforcement matrix](../ENFORCEMENT.md).

## References

- [TECH-006 Lessons From Verified Recoveries](TECH-006-lessons-from-verified-recoveries.md)
- [TECH-007 Exceptions Need the User's Words](TECH-007-exceptions-need-the-users-words.md)
