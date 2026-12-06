# [TECH-001] Python Standard Library Runtime

**Date**: 2026-12-05

**Status**: Accepted

## Context

Claude Code ships as a native binary, so Node is not guaranteed on a user's machine. macOS (with Command Line Tools) and Linux ship `python3`. A plugin installs by cloning its marketplace repository, with no build or package step.

## Decision

Norma runs on Python 3.9 or newer using only the standard library: no third-party packages, no build step, no network.

- [`bin/norma`](../../plugins/norma/bin/norma) refuses an older Python; at session start it says so once and stays out of the way.
- [`hooks/run.sh`](../../plugins/norma/hooks/run.sh) does the same when `python3` is missing.
- The manifest declares an empty `network.hosts` list.

## Consequences

### Positive

- Installing is cloning; there is nothing to resolve, compile or download.
- The runtime surface is small and easy to audit.

### Negative

- Python 3.9 limits language features (`from __future__ import annotations`, `typing.List`).
- Parsing that a library would give (YAML, shell grammar) is hand-written and best effort.

## Enforcement

Review, plus the version gate in `bin/norma` and `network.hosts: []` in [`plugin.json`](../../plugins/norma/.claude-plugin/plugin.json). See the [enforcement matrix](../ENFORCEMENT.md).

## References

- Considered: Node/TypeScript (runtime not guaranteed, build step), bash with jq (jq not guaranteed, fragile parsing), a compiled binary (per-platform builds, opaque to review).
