# [PROCESS-001] Decision Records

**Date**: 2026-12-06

**Status**: Accepted

## Context

Design notes that mix rationale, current behaviour and history go stale: they restate what the code and README already say, and readers cannot tell which parts still hold.

## Decision

- ADRs in [`adrs/`](../README.md) hold decision rationale only, one decision per file, from [`TEMPLATE.md`](../TEMPLATE.md).
- The README owns user-facing behaviour. Code, tests and `plugin.json` own executable behaviour. ADRs link to them instead of copying them.
- Readers load ADRs progressively: the index, one category, then matching ADRs.
- An Accepted ADR is changed only by a new ADR that supersedes it.
- Adding, moving or superseding an ADR updates its category index, [`rules.yml`](../rules.yml) and the [enforcement matrix](../ENFORCEMENT.md) in the same change.

## Consequences

### Positive

- Each fact has one home, so a behaviour change is a one-place edit.
- Agents and reviewers load only the decisions that bear on a change.

### Negative

- Superseding instead of editing adds files over time.
- Three indexes must stay consistent.

## Enforcement

Review, with [`.coderabbit.yaml`](../../.coderabbit.yaml) checking ADR structure and index consistency. See the [enforcement matrix](../ENFORCEMENT.md).

## References

- [ADR index](../README.md)
