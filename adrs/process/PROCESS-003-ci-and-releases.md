# [PROCESS-003] CI and Releases

**Date**: 2026-12-06

**Status**: Accepted

## Context

Everything under the plugin folder is copied to every user's machine on install. Claude Code installs an update only when the plugin's version changes, so the version on `master` is what users run. Supersedes [PROCESS-002](PROCESS-002-tests-and-release.md), which bumped the version with every shipped change.

## Decision

- Only [`plugins/norma/`](../../plugins/norma/) ships. Tests, ADRs and repository tooling live outside it.
- Tests use the standard library's `unittest`, sit in [`tests/`](../../tests/), and run against the plugin source. Every behaviour change comes with tests for its success, failure and edge paths.
- Every pull request and push to `master` runs the [Tests](../../.github/workflows/tests.yml) workflow (Python 3.9 and 3.14) and the [Static Checks](../../.github/workflows/static.yml) workflow (Pyflakes, ShellCheck, whitespace, `claude plugin validate` for the plugin and the marketplace).
- A release is a `version` bump in [`plugin.json`](../../plugins/norma/.claude-plugin/plugin.json) on `master`, following semantic versioning, and nothing else changes the version. The `/release` skill audits the bump, writes the notes and, once approved, starts the [Release](../../.github/workflows/release.yml) workflow, which commits the bump and publishes tag `vX.Y.Z` with a GitHub release.

## Consequences

### Positive

- Users receive only the plugin.
- Tags, releases and the installed version always agree.
- Changes accumulate on `master` and reach users only when a release is approved.

### Negative

- Tests need `PYTHONPATH=plugins/norma` to import the package.
- The release workflow pushes to `master`, so branch protection must allow it.

## Enforcement

Automated: the Tests and Static Checks workflows. The Release workflow refuses a target commit whose checks did not pass, a moved `master`, malformed tags, a `plugin.json` version that differs from the latest tag, and a version below it. See the [enforcement matrix](../ENFORCEMENT.md).

## References

- [PROCESS-002 Tests and Release](PROCESS-002-tests-and-release.md), superseded.
- [TECH-001 Python Standard Library Runtime](../architecture/TECH-001-python-standard-library-runtime.md)
- [`.ai/skills/release/SKILL.md`](../../.ai/skills/release/SKILL.md)
