# [TECH-002] Working Session Is the Extractor

**Date**: 2026-12-05

**Status**: Accepted

## Context

Deciding whether a remark is durable knowledge, who said it, why, and whether it replaces an existing rule needs the conversation. The Claude session doing the work already holds it.

## Decision

Norma calls no model. The working session is the extractor:

- At session start a hook gives Claude the record protocol (`PROTOCOL` in [`hooks.py`](../../plugins/norma/norma/hooks.py)).
- Hooks raise deterministic cues: lexical prompt cues and verified failure–recovery pairs.
- Claude records with `norma record` (one validated JSON record on stdin) or dismisses the cue with `norma dismiss`.
- The `Stop` hook reminds once about a cue that was neither recorded nor dismissed.
- A record is stored synchronously, before the CLI returns.

## Consequences

### Positive

- No added latency or cost, and no transcript copied to another process.
- Nothing spawns a model, so hooks cannot recurse.

### Negative

- Recall depends on Claude following the protocol.
- Lexical cues miss some phrasings.
- The protocol costs context in every session.

## Enforcement

Tested by [`test_hooks_and_cli.py`](../../tests/test_hooks_and_cli.py) and [`test_hold.py`](../../tests/test_hold.py). See the [enforcement matrix](../ENFORCEMENT.md).

## References

- [TECH-001 Python Standard Library Runtime](TECH-001-python-standard-library-runtime.md)
- Considered: a `claude -p` extractor at `Stop` or `SessionEnd` (seconds per call, needs the transcript, killed at teardown); prompt or agent hooks (they return only an ok flag and a reason).
