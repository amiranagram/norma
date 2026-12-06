# Architecture Decision Records

ADRs record why Norma is built the way it is. They hold decisions and trade-offs, not specifications.

## Read progressively

1. Start here.
2. Open the one category index that matches the change.
3. Open only the ADRs whose scope matches.
4. Follow references only when needed.

Route a task with [`rules.yml`](rules.yml). Find the checks behind a decision in the [enforcement matrix](ENFORCEMENT.md).

## Categories

| Category | Scope |
| --- | --- |
| [Architecture](architecture/README.md) | Runtime, storage, learning, delivery, enforcement and safety |
| [Process](process/README.md) | Decision records, tests and releases |

## Sources of truth

- ADRs own decision rationale.
- [`README.md`](../README.md) owns user-facing behaviour: install, commands, and what is written where.
- Code, tests and [`plugin.json`](../plugins/norma/.claude-plugin/plugin.json) own executable behaviour.

Link to these sources instead of copying them into an ADR.

## Lifecycle and naming

Statuses are `Draft`, `Accepted`, `Deprecated` and `Superseded`. A Draft may change. An Accepted ADR is a historical record: a changed decision gets a new ADR that supersedes it, and the two link to each other.

IDs are `TECH` or `PROCESS` plus the next number in the category. Files are named `<ID>-<kebab-case-title>.md`. Start from [`TEMPLATE.md`](TEMPLATE.md).
