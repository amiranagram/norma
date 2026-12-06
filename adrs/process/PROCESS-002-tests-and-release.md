# [PROCESS-002] Tests and Release

**Date**: 2026-12-06

**Status**: Superseded by [PROCESS-003](PROCESS-003-ci-and-releases.md)

## Context

Everything under the plugin folder is copied to every user's machine on install, and Claude Code installs an update only when the plugin's version changes.

## Decision

- Only [`plugins/norma/`](../../plugins/norma/) ships. Tests, ADRs and repository tooling live outside it.
- Tests use the standard library's `unittest`, sit in [`tests/`](../../tests/), and run against the plugin source. Every behaviour change comes with tests for its success, failure and edge paths.
- `claude plugin validate` passes for the plugin and the marketplace.
- Every change to shipped behaviour bumps `version` in [`plugin.json`](../../plugins/norma/.claude-plugin/plugin.json), following semantic versioning.

## Consequences

### Positive

- Users receive only the plugin.
- A release reaches existing installs reliably.

### Negative

- Tests need `PYTHONPATH=plugins/norma` to import the package.
- A forgotten version bump leaves users on the old release.

## Enforcement

Review, plus [`./check`](../../check), which runs `claude plugin validate`. See the [enforcement matrix](../ENFORCEMENT.md).

## References

- [TECH-001 Python Standard Library Runtime](../architecture/TECH-001-python-standard-library-runtime.md)
