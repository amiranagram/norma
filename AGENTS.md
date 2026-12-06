# Norma

A Claude Code plugin that records project decisions, delivers each where it applies, and retires it when it stops being true. [`README.md`](README.md) owns user-facing behaviour.

## Layout

- `plugins/norma/` ships to every user on install: runtime files only.
- `tests/`, `adrs/`, CI (`.github/workflows/`), the shared `release` skill (`.ai/skills/`, linked into `.claude/` and `.pi/`) and repository tooling (`check`, `try-plugin`) stay outside it.

## Code

- Python 3.9 syntax, standard library only.
- Write files only through `store.persist`; it checks every byte for secrets.
- Keep `items`, `scope`, `cues` and `intent` pure: no file, git or process access.
- Hooks fail open: on any error they return no output and exit 0.
- Git calls read only; validate ids from the store before they reach git.
- Store metadata only: names, hashes, exit codes. Prompts, tool output and secret values stay out of every file.
- Comments state behaviour or a non-obvious reason, in a line or two.

## Commands

- Tests: `PYTHONPATH=plugins/norma python3 -m unittest discover -s tests`
- Repository check, including `claude plugin validate`: `./check`
- Live session with only this plugin: `./try-plugin <project folder>`
- Release: `/release <major|minor|patch>`; only the Release workflow changes the version.

## Decisions

Before changing storage, delivery, learning, enforcement, secrets, the staged check, tests or releases, find the matching ADR through [`adrs/rules.yml`](adrs/rules.yml) and read it. A changed decision gets a new ADR from [`adrs/TEMPLATE.md`](adrs/TEMPLATE.md) that supersedes the old one.

## Domain language

Use these terms in code, tests, messages and ADRs.

- **Item**: one piece of durable project knowledge; kind is decision, convention, procedure or constraint.
- **Statement**: an item's one-line imperative form, as delivered. **Rationale**: the reason given, never inferred. **Provenance**: who stated it (user, a named person, or observed), when and how.
- **Scope**: where an item applies: global, paths, a task (trigger words) or a command.
- **Status**: `active`, `needs-review` (uncertain; neither delivered nor enforced), or `retired` (reason kept).
- **Condition**: an observable fact that ends an item. **Target**: a file an item names, followed when it moves.
- **Revision**: a recorded change to an item. **Supersession**: a revision in which a newer item, or a `CLAUDE.md` line, is replaced.
- **Exception**: an item that narrows a parent item in a smaller scope; delivered and enforced with its parent.
- **Projection**: a rule file generated from active items. **Injection**: delivery by a hook when a scope matches. **Delivery**: either one.
- **Cue**: a signal that a moment may hold knowledge; the working session decides whether it becomes an item.
- **Lesson**: a procedure learned from a failure and its verified recovery. **Advisory**: evidence of a procedure that keeps failing with no recovery yet.
- **Action**: a tool call in normalised form. **Guard**: an item's deterministic predicate on actions. **Violation**: a distinct action a guard catches. **Escalation**: the revision that makes a guard block.
- **Secret**: a credential value; its name may be kept, its value never.
