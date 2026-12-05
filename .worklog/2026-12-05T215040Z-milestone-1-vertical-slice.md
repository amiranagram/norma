# Milestone 1: secret-safe capture and cross-session recall

**Their words:**

[pasted: approval of the architecture with five decisions (Python stdlib runtime with diagnostics; working agent as extractor; the first-write gate as context delivery, never a violation; generated `.claude/rules/precedent/` files; canonical JSON store). It adds requirements:
- bounded cue reminders;
- trigger aliases and exclusions;
- secrets rejected before any staging file is written, and untrusted input;
- consistency and recovery rules;
- TDD and vertical slices.

It asks to update the architecture doc, commit the docs milestone, then build milestone 1 (secret boundary, store, atomic persistence, record CLI, validation, projections, automatic capture, cross-session recall), verify it with try-plugin, commit in small steps, and report. About 110 lines.]

**What I did:**
- I added the approved amendments (B1–B5) to `docs/architecture.md` and committed the docs milestone. I committed on a new `dev` branch, not `main`, because my standing rule is to branch before committing on a default branch. `main` is unchanged and can be fast-forwarded.
- I implemented `solution/` with Python standard library only:
  - `secrets.py`: SecretGuard;
  - `store.py`: the single gated writer, atomic writes, flock, backup and repair;
  - `items.py`: strict validation and the consolidation decision;
  - `scope.py`: globs matching Claude Code semantics;
  - `projector.py`: rule files, with hand-edit detection;
  - `cues.py`;
  - `service.py`: use cases, the cue ledger, the first-write gate and the sweep;
  - `hooks.py` and `cli.py`;
  - `bin/precedent`, `hooks/run.sh` (python3 diagnostics) and `hooks/hooks.json`.
- I renamed the plugin to `precedent` in both manifests.
- I wrote the tests first per module: 50 unittest tests, all passing on Python 3.14. The code parses as 3.9 grammar, but I did not run it on a 3.9 interpreter because none is installed.
- I ran real sessions through `./try-plugin` with `-p` on haiku and sonnet against a throwaway fixture project in `/tmp`, which I deleted afterwards. Results:
  - a decision stated in passing was recorded with attribution and reason, and a fresh session applied it;
  - a no-plugin baseline did not apply it;
  - path-scoped knowledge was delivered by the first-write gate;
  - a false-positive cue was dismissed;
  - a superseding decision replaced the old line;
  - no secret was persisted.
- The e2e runs exposed three problems, which I fixed:
  - placement rules were path-scoped, so they never loaded: fixed in the protocol, plus the gate;
  - the gate deferred the same item twice: it now gates once per item revision;
  - a same-scope contradiction was added as a new line instead of superseding: fixed with a same-scope candidate search.
- I made four commits on `dev`.

**Files changed:** `docs/architecture.md`, `.gitignore`, `.claude-plugin/marketplace.json`, `solution/` (manifest, `bin/`, `hooks/`, `precedent/*.py`, `tests/*.py`), this entry

**Where it stands:** Milestone 1 is done and verified. Waiting for their review before milestone 2. Still open for them:
- the README is still the brief, so `./check` fails on it;
- fast-forwarding `main` to `dev`;
- the marketplace owner name;
- a licence choice.
