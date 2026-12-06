# [TECH-004] Secret-Checked Write Path and Fail-Open Hooks

**Date**: 2026-12-05

**Status**: Accepted

## Context

Norma writes files that are committed and shared, and a stored secret is unrecoverable once pushed. Norma also runs inside every hook of the user's session, so a Norma bug must never stop their work.

## Decision

[`store.persist`](../../plugins/norma/norma/store.py) is the only function that writes file content Norma keeps: the store, its backup, projections, `CLAUDE.md` edits, ledgers and the undo log.

- It checks the final bytes with [`SecretGuard`](../../plugins/norma/norma/secrets.py) before anything touches disk: values from `.env*` files and secret-named environment variables, provider token formats, credential assignments and flags, and high-entropy strings.
- It fails closed. A rejection names the field that tripped, never the value.
- Writes are atomic (temp file, `fsync`, rename), and read-modify-write cycles run under an exclusive `flock`.
- Session start sweeps every stored copy against the secrets known now.
- Prompts, tool output and error text are never passed to persistence.

The one file written elsewhere is Claude Code's session environment file (`CLAUDE_ENV_FILE`), which receives the project directory and session id.

Every hook catches every exception and exits 0 with no output.

## Consequences

### Positive

- One function to audit for what reaches disk.
- A late-discovered secret is purged everywhere Norma controls.

### Negative

- A false positive loses a record; Claude restates it with the variable's name instead of its value.
- Hook failures are silent; `NORMA_DEBUG=1` prints the exception type.

## Enforcement

Tested by [`test_secrets.py`](../../tests/test_secrets.py), [`test_lock_coordination.py`](../../tests/test_lock_coordination.py) and [`test_store_and_projections.py`](../../tests/test_store_and_projections.py). See the [enforcement matrix](../ENFORCEMENT.md).

## References

- [TECH-003 Canonical Store and Generated Projections](TECH-003-canonical-store-and-generated-projections.md)
