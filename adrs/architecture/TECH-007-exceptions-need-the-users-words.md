# [TECH-007] Exceptions Need the User's Words

**Date**: 2026-12-06

**Status**: Accepted

## Context

A record that narrows an existing rule is either an exception (both rules stay) or a revision (the old rule is replaced). Claude can narrow a scope on retry so that a revision passes as an exception, which leaves two contradicting rules active.

## Decision

`"resolution": {"narrows": ...}` is accepted only when a user turn, the one that raised the decision or a later one, limits the rule ("only", "except", "just for", "… are fine") and names a place, command or audience the parent's scope lacks.

- An exception's wildcard is no wider than what the user named.
- The turns are read from the session transcript at that moment; nothing from them is stored. Turns in which the user asked not to remember anything are ignored.
- Otherwise the record is rejected with the instruction to supersede instead.

## Consequences

### Positive

- Contradicting rule pairs cannot accumulate.
- Exceptions match what the user actually allowed.

### Negative

- The check needs the transcript; outside a hooked session (setup, scripts) there is nothing to judge by, and the exception is accepted unchecked.
- An exception phrased unusually must be restated.

## Enforcement

Tested by [`test_intent.py`](../../tests/test_intent.py), [`test_exception_wording.py`](../../tests/test_exception_wording.py) and [`test_policy_capture.py`](../../tests/test_policy_capture.py). See the [enforcement matrix](../ENFORCEMENT.md).

## References

- [TECH-005 Progressive Deterministic Enforcement](TECH-005-progressive-deterministic-enforcement.md)
