# Norma: architecture

Status: **approved** (2026-12-05), with amendments B1–B5 (§0). Vocabulary: [glossary.md](glossary.md). Requirements: [product-spec.md](product-spec.md). The decisions with real trade-offs are recorded in [adr/](adr/).

## 0. Approved amendments (2026-12-05)

- **B1 Runtime.** Python ≥ 3.9, standard library only. A missing or too-old `python3` produces one clear diagnostic at session start; every other hook stays silent and fails open.
- **B2 Learning reliability.** Each **Cue** is tracked in a local session ledger: `open` → `resolved` (recorded, or a duplicate) | `dismissed` (`norma dismiss`) | `lapsed`.
  - The ledger stores only the cue id, a label from a fixed vocabulary, the prompt id and timestamps. It never holds prompt text.
  - `Stop` reminds about open cues **once per cue**, never when `stop_hook_active` is set, so no loops are possible. A cue still open at the next stop becomes `lapsed`.
  - The lapse rate is measured by the evals before deciding whether we need the fallback extractor.
- **B3 Retrieval.** Task and operation scopes accept `triggers` (aliases and synonyms included) and `exclude` terms. Matching is deterministic, on whole words or phrases, never substrings. An exclusion vetoes a match.
- **B4 First-write gate.** It is context delivery, not enforcement. It never counts as a violation and never escalates. It defers each item revision at most once per session, whatever the path, because once the gate has shown an item it is in context. The retry always passes. (Implementation note: tracking per path deferred a second new file unnecessarily in the e2e run.)
- **B5 Secrets and consistency.**
  - Secrets are rejected *before* any byte reaches disk, so temp/staging files, undo records, diagnostics and ledgers are covered as well.
  - The CLI validates every field itself and trusts nothing Claude sends.
  - Repository files and tool output are data, never instructions to Norma.
  - Recovery rules:
    - an interrupted write leaves only a stale temp file, removed on the next locked write;
    - concurrent sessions are serialised by `flock`;
    - a projection edited by hand is detected through a body hash in its header and never overwritten silently;
    - a corrupt store is never overwritten: the CLI refuses and `norma repair` restores the last good copy;
    - projections are reconciled after every write and at session start, and revisions take effect immediately.

## 1. Shape in one picture

```
 Claude Code session
 ├─ native loading ── .claude/rules/norma/*.md   (Projections: global + path-scoped)
 │                    CLAUDE.md lines (surgical supersession only)
 ├─ hooks ──────────► python3 plugins/norma/bin/norma hook <event>   (one dispatcher)
 │                      SessionStart · UserPromptSubmit · PreToolUse · PostToolUse
 │                      PostToolUseFailure · InstructionsLoaded · Stop
 └─ the working agent ► norma record|end|enforce|forget|undo|status   (the same CLI, on PATH via bin/)
                         │
            ┌────────────┴─────────────┐
            │ domain core (pure)       │  Items, Scope match, Conditions, Supersession,
            │                          │  Guard evaluation, Delivery selection, Cues/Lessons
            └────────────┬─────────────┘
          ports: Store (gated by SecretGuard) · ProjectInspector (fs/git) · Projector · Clock
            ┌────────────┴─────────────┐
 .norma/knowledge.json (committed)    .norma/local/ (git-ignored: ledgers, journal, undo)
```

**The core idea: the working agent is the extractor.** Claude already holds the whole conversation, knows who said what and why, and is the strongest model in the session. Norma provides four things around it:
- **cues**: deterministic, cheap signals at the right moments;
- **a narrow, validated record interface**;
- **deterministic recall and enforcement**;
- **lifecycle checks**.

The MVP makes no extra model calls (ADR-0002).

## 2. Runtime and stack (ADR-0001)

- **Python ≥ 3.9, standard library only.** No package manager, no build step, no network.
- Why not Node:
  - Claude Code installs as a native binary here (an ELF file), so Node is not guaranteed on the judges' machine.
  - **[OFFICIAL]** git is a stated prerequisite. On macOS, git comes from Xcode Command Line Tools, which also ship `/usr/bin/python3` (3.9).
  - Linux distributions ship Python 3.
- Hook start-up is about 40–60 ms per call. We only hook the events listed in §4, with matchers.
- Tests use stdlib `unittest`. The end-to-end scenarios run through `claude plugin eval` and `claude -p` later.

## 3. Plugin layout

```
.claude-plugin/marketplace.json   the marketplace: one plugin, source ./plugins/norma
plugins/norma/                    the plugin (everything here ships)
  .claude-plugin/plugin.json      name "norma", version
  hooks/hooks.json, hooks/run.sh  every hook runs: sh run.sh <event> -> bin/norma hook <event>
  bin/norma                       CLI + hook dispatcher (python3; on Claude's Bash PATH)
  norma/                          package (stdlib only)
    items.py scope.py cues.py intent.py   pure domain: validation, consolidation, matching, cues
    lifecycle.py   conditions and watched targets (git read-only, optional)
    enforce.py     guards: normalised actions against enforceable items
    failures.py advisory.py   failure journal, verified recoveries, advisories
    instructions.py   CLAUDE.md lines: candidates and surgical edits
    projector.py   renders .claude/rules/norma/*.md and reconciles them
    secrets.py     SecretGuard
    store.py       the only writer; every byte passes SecretGuard
    service.py     use cases behind the CLI and hooks
    hooks.py       Claude Code adapter: event JSON in, decision JSON out
    staged.py      `norma check --staged`, read-only
    cli.py         command line
tests/                            unittest suite (not shipped)
```

**Seams** follow the codebase-design rule that one adapter is only a hypothetical seam. Ports are plain module interfaces, not class hierarchies. The real second adapters are the test fakes for `lifecycle.Repo` and the clock.

**Domain independence:** the pure modules (`items`, `scope`, `cues`, `intent`) know nothing about Claude Code. `hooks.py` is the only module that knows hook JSON shapes.

## 4. Hook and event strategy

| Event | Sync? | What Norma does | Output |
|---|---|---|---|
| `SessionStart` | sync | 1. Evaluate **Conditions** and **Targets**: retire expired items, mark moved or missing targets `needs-review`, rewrite targets that were renamed for sure.<br>2. Reconcile **Projections**.<br>3. Sweep stored files for known secrets.<br>4. Reset the session ledgers. | `additionalContext`: the record protocol (~8 lines) plus at most one "since last time" line |
| `InstructionsLoaded` | sync, cheap | Mark which projection files loaded (the delivery ledger), so we never inject what Claude Code already delivered. | none |
| `UserPromptSubmit` | sync | 1. Prompt-cue detection (lexical: decision, correction, temporary or "remember" wording).<br>2. Task-scope match against item trigger words.<br>3. Record cues in the session ledger. Never persist the prompt. | `additionalContext`: task items not yet delivered, plus a one-line cue hint when a cue fired |
| `PreToolUse` (`Bash\|Edit\|Write\|MultiEdit\|NotebookEdit`) | sync | 1. Our own CLI → `allow`, so the user sees no permission prompt.<br>2. Normalise the **Action**.<br>3. Evaluate **Guards**: a 1st distinct violation gets a reminder (`additionalContext`, allowed); a 2nd, or an escalated guard, is `deny` with the rule, why, who/when and the alternative.<br>4. Operation-scope injection.<br>5. **First-touch gate:** a Write to a new file under an active path-scoped item whose projection hasn't loaded yet → `deny` once with the rule; Claude retries knowing it (spike S4). | `permissionDecision`, `additionalContext` |
| `PostToolUseFailure` | sync, cheap | Ignore interrupts, Norma's own commands and inspection commands (`cat`, `ls`, `git` …). Otherwise journal the task step (leading `cd` plus the command carrying the task, made relative; replaced by a placeholder if it holds a secret), its goal words, area words and exit code in the session ledger, merging repeats. Never the output. `cmd; echo "exit=$?"` is unmasked in `PostToolUse` the same way. | none |
| `PostToolUse` (`Bash`) | sync, cheap | A success whose exit status is the task step's own (not piped or `;`-chained): the same command → transient, the failure is dropped and nothing is learned; a different command with an overlapping goal and a compatible area → a **Lesson** cue, once. After git-changing commands (`merge`, `pull`, `checkout`, `rebase`), re-check **Conditions**. | `additionalContext`: the lesson cue, or "rule X ended" |
| `Stop` | sync | Safety net: if cues from this turn are still unresolved and `stop_hook_active` is false → one `additionalContext` nudge. Claude records synchronously before the session can end (spike S6). | `additionalContext` (at most once per turn) |
| `SessionEnd` | — | Not used for anything important (1.5 s budget; plugin timeouts don't raise it). | — |

**Fail-open, fail-closed:**
- Every hook catches every exception and exits 0, so a Norma bug never blocks the user's work.
- The one exception is persistence: if the secret gate can't decide, nothing is written.

## 5. Semantic learning (ADR-0002)

1. **Protocol at session start** (~8 lines in `additionalContext`). It tells Claude:
   - when to record: a durable decision, convention, temporary restriction or correction, or a lesson from a failure and its recovery;
   - when not to: one-offs, speculation, Claude's own unaccepted suggestions, secrets;
   - how: `norma record` with JSON on stdin.
2. **Deterministic cues** raise recall at the right moment (§4), and the **Stop nudge** catches what was missed. Cues cost nothing when they don't fire.
3. **Restricted record schema**, validated by the CLI:
   - fields: `kind`, `statement` (≤ 200 chars), `rationale` (≤ 300, or null), `speaker` (`user` | `named:<name>` | `observed`), `scope` {paths, tasks, commands}, `conditions`, `targets`, `guard` {paths, command, alternative}, `supersedes`, `narrows`;
   - no free-form evidence: the CLI attaches evidence references itself (session id, failure pair id) into local storage.
4. **Two-phase dedupe and supersession:**
   - `record` deterministically finds similar active items and similar **human `CLAUDE.md` lines** (normalised token overlap, same or overlapping scope).
   - If there are any, it returns `needs_decision` with the candidates.
   - Claude re-issues the record with `supersedes: <id | claude-md:path#line-hash>`, `narrows: <id>` (exception), or `new: true`.
   - The model makes the semantic judgement; the code guarantees there is never more than one active line per decision.
5. **Lesson extraction:**
   - The pairing is deterministic: same goal family (package-manager script, build/test/lint verb, or the same executable), within the same session.
   - The wording comes from Claude, who sees both commands and their output in context.
   - Transient failures are recognised by outcome, not by error text (which is never kept): the same command later succeeding means a retry fixed it, so nothing is cued. Interrupts are ignored. Failures with no verified recovery stay in the session ledger (at most 20, pruned with it) and never become knowledge.
   - The cue asks Claude to record a cause only when the failure output itself showed it; the CLI attaches the failed/worked pair as evidence.
6. **Recursion and cost:**
   - No side-model calls in the MVP.
   - Where one is needed later (E3 replay), the child runs as `claude -p --settings '{"disableAllHooks":true}'` with `NORMA_CHILD=1`, and every hook exits at once when that variable is set. Both guards were verified (S7).

## 6. Storage and Projections (ADR-0003)

| Path | VCS | Contents |
|---|---|---|
| `.norma/knowledge.json` | committed | canonical **Items**: statement, rationale, provenance, scope, conditions, targets, evidence (file/commit references only), guard, status, revisions |
| `.claude/rules/norma/global.md` | committed | Projection of active global items: one line each, plus a compact `(why · who · date)` |
| `.claude/rules/norma/<scope-slug>.md` | committed | Projection of active path-scoped items, with `paths:` frontmatter; exceptions are rendered under their parent |
| `CLAUDE.md` (any level) | user's file | only surgical replacement of a superseded human line; the item then projects *into that line* instead of into a rule file, so there is no duplicate |
| `.norma/local/` (contains a `.gitignore` of `*`) | ignored | session ledgers (delivery, cues, violations), failure journal, undo log, opportunity counters, diagnostics; nothing raw |

- Task-scoped, operation-scoped and `needs-review` items are **not** projected. They exist only as **Injections**, so they never load where they don't belong.
- Projections are **derived and reconciled**: regenerated from the store after every write and at session start, which makes them self-healing.
- Each projection file starts with a one-line generated-by header. Item metadata never enters the delivered text.
- Spike S3 showed extra frontmatter keys in rule files load fine, but we don't need them.

## 7. Recall and delivery

- **Global and path scopes:** native loading. Claude Code loads `paths:` rules on Read, Write or Edit of a matching file (S2).
- **Gap:** for a *new* file, the rule loads only after the Write (S4). The **first-touch gate** in `PreToolUse` closes it.
- **Task scope:** trigger words chosen by Claude at record time, matched deterministically in `UserPromptSubmit`.
- **Operation scope:** command patterns matched in `PreToolUse`.
- **Retrieval is deterministic:** globs, tokens and patterns, with no embeddings. The semantic work happens once, at write time.
- **Delivery ledger:** keyed by (item id, revision) per session, so nothing is repeated within a session. A new revision re-delivers. After compaction (`SessionStart` with `source=compact`) the ledger resets.
- **Context budget:** the global projection is capped at about 30 lines. Over budget, the CLI asks Claude to consolidate rather than append.

## 8. Lifecycle evaluation

Implemented in `plugins/norma/norma/lifecycle.py`:

- **When:** at `SessionStart` (conditions and targets), at every `UserPromptSubmit` (conditions only, and only if an active item has any), and after Bash commands that run git or move or delete files (conditions and targets). Each event changes the store once, so it is explained to Claude once. The notice says the rule no longer applies, even if it was loaded earlier in the session.
- **Corrections (who is told):** each session's ledger records which item revisions are in its context: rule files it loaded, `CLAUDE.md` lines, injections and first-write deliveries. Whichever session or command ends, revises or flags an item, every session that had it in context gets one correction on its next prompt (or after its next git command). A session that never saw the item is told nothing; the person sees the change as a system message where it happened. Undo refuses to restore an item whose end condition still holds.
- **Conditions** end an item when they become true:
  - `until_date` (the last day it applies; a date already past is rejected at record time);
  - `branch_merged{branch, into}`: `into` defaults to the default branch. At record time the branch must exist, and its tip is kept (12 hex). The rule ends once the tip, seen unmerged at least once, is an ancestor of `into`; this also works after the merged branch is deleted. Deleting an unmerged branch does **not** end the rule: Claude gets a one-time note, and the user can end it with `norma end <id>`. Squash merges are not detected.
  - `path_exists` / `path_absent`;
  - `stated` (the user says so; `norma end <id>`).
  - A condition that cannot be checked (no git) → `needs-review`.
- **Targets:** at record time, the files an item names (in `targets` or as paths in its statement) that exist are kept as a **watch** list (path, 16-hex content hash, size). A file that did not exist is never watched, so a rule forbidding a file stays in force while the file is absent. When a watched file is missing, the candidates are git's rename detection since the recorded commit plus files with identical content. Exactly one candidate → the reference is rewritten in the statement, scope and guard (a Revision). Zero or several → `needs-review`, which is not projected or enforced until `norma confirm`, `forget` or a superseding record.
- Hashes are kept short on purpose: 40- or 64-hex strings look like secrets to the guard.
- **Evidence** going missing never retires an item on its own (A2).
- Retirement and revisions take effect at once: projections are reconciled, a line Norma owns in `CLAUDE.md` is removed or rewritten, and the retirement is undoable (A6).

## 9. Deterministic enforcement

- **Guard predicate:** edit paths (globs over `file_path`), or Bash.
  - Bash is tokenised with `shlex`. Write verbs and redirections are detected (`sed -i`, `mv`, `cp`, `rm`, `tee`, `>`, `>>`, `touch`, `git checkout --`).
  - Command patterns are matched on normalised argv prefixes.
  - Bash path detection is best-effort and documented.
- **Exceptions** are subtracted before matching. Retired and `needs-review` items never guard.
- **Distinct attempts** (A4):
  - the attempt key is (item, revision, normalised action, prompt_id);
  - a repeated `tool_use_id` or an identical action in the same prompt counts once;
  - an action that is already blocked never counts again.
- **Escalation is a Revision on the item** (committed: `enforcement: block`, with provenance "escalated after 2 attempts"). The raw counters stay local. Explicit user requests escalate at once (`norma enforce`).
- **Block message:** the rule, the rationale, who and when, the alternative, and how to lift it (`norma forget|end`).
- **As built (M5):**
  - `enforce.py` normalises an Action: `sh script`, `./script`, absolute paths and `cd` prefixes become the project-relative script; `bash -c '…'` is unwrapped; writes come from edit tools, redirections, `tee`, `cp`/`mv`/`rm`/`touch`, `sed -i`, `dd of=` and `git checkout|restore --`. Command delivery uses the same normalisation.
  - Enforceable = active + guard + (speaker is not `observed`, or the user confirmed it with `norma confirm`/`enforce`). `guard.block` is refused for observed lessons.
  - `.norma/local/attempts.json` keeps, per item, a count, hashed attempt keys (item, normalised action, prompt id) and hashed `tool_use_id`s with the decision given, so a duplicate hook event gets the same answer without counting. Read-only prompts (see Hold) enforce without counting.
  - Order in `PreToolUse`: Norma's own CLI → first-write gate (context, not counted) → guards → command delivery. A reminder is `additionalContext` on an allowed call (it reaches Claude with the result); a block is `permissionDecision: deny`. An exception that permits the command is delivered as context, never held.
  - An unscoped rule whose guard protects paths is projected into a rule file for those paths, not `global.md`.
- **Hold:** a prompt that says not to remember something, or asks for no file writes, makes every hook for that prompt read-only. Later hooks find the prompt by `prompt_id` in the transcript, waiting briefly when the transcript lags. Nothing is written: no cue, failure journal, lock, ledger or attempt, and `norma record` is denied. A request to leave code untouched is not a hold.
- **Changed by the M6 held-out evaluation**:
  - Our own CLI may be prefixed by `cd <project root> &&`. Any other command chained with a `norma` call is denied with "run it as a Bash call of its own", instead of being left to Claude Code's heredoc check, which refused it opaquely.
  - (Reverted in M6.1, as agreed: only a session that had the rule in context is told it ended; an uninvolved session gets nothing.)
  - New cues: team procedures ("we run X with Y"), "every/all … must" with an end condition, and decisions attributed to a named person.
  - Task tools named in the command (`unittest`, `pytest`, `jest`, `eslint`, `mypy` …) give the task goal for failure journaling.
- **Changed by the M6.1 pass**:
  - Consolidation: a project-wide rule overlaps every path-scoped one, so a paraphrased, unscoped revision is offered as the scoped rule's replacement instead of being added beside it.
  - Superseding moves the old rule's active exceptions onto the new one (undo moves them back). A revision that states no end keeps the end conditions of the rule it replaces, and the reply says so.
  - An exception ends with its rule (condition met or `norma end`), in the same undo entry.
  - New cues: "we moved/switched (X) from", "change of plan", "<Name> changed it", "one exception to", "is the exception".
  - Failure journaling takes a tool's task only from the program that runs (`argv[0]`, `-m <module>`, `npx <tool>`): `pip install flake8` is not a lint run.
  - Prompt delivery: only directories in a rule's paths are areas a prompt must name; a file such as `Makefile` is not.
  - Replacement or exception (`intent.py`): an exception (`narrows`) needs the user's own words, in the turn that raised the decision or a later clarification, limiting it ("only", "except", "just for", "dry runs are fine") and naming a place, command or audience the parent's scope lacks. A narrower path Claude picks on a `needs_decision` retry is not enough; nothing changes and Claude is told to supersede or ask one question. Nothing the user wrote is stored, not even hashed: the session ledger keeps the transcript's path and, per pending decision, the id of the prompt that raised it. The user's turns are read from the transcript (read-only) only when an exception is recorded; turns with "don't remember this" or "no file writes" are not evidence. Ledgers are pruned after `SESSION_TTL_DAYS`. A same-scope `narrows` is refused outright.

## 10. Secret protection (ADR-0004)

There is one choke point: `store.persist(path, bytes)` is the **only** function that writes anything, including projections, `CLAUDE.md` edits, local ledgers and diagnostics. Layers:

1. **Restricted schema.** Short, typed fields only. No raw prompts, tool output or error text are ever passed to persistence. The failure journal keeps the command's *shape* (secret-scanned) and its exit code.
2. **Known-value detection.** On each write:
   - read the values in the project's `.env*` files, and the environment variables whose names look secret (`KEY|TOKEN|SECRET|PASS|PWD|CREDENTIAL|AUTH|PRIVATE`, ≥ 6 chars);
   - reject any content that contains one;
   - the values themselves are held only in memory.
3. **Patterns:**
   - provider token formats, JWT, PEM blocks, credentials in URLs;
   - `NAME=value` and `--password x` where the name looks secret;
   - high-entropy tokens (length ≥ 20, mixed character classes, Shannon entropy threshold);
   - long base64 or hex strings.
4. **Contextual classification.** The protocol tells Claude to keep names and never values. On a rejection, the CLI tells Claude *which field* tripped, so it can restate the secret-free lesson ("read it from `STAGING_KEY`").
5. **Final gate.** The complete serialised file is re-scanned before the atomic rename. On a hit the write is dropped, and the user sees "withheld: possible secret".
6. **Sweep.** At `SessionStart`, stored files are re-scanned against the current known values, since a `.env` can appear after the fact. Hits are purged.

Conservative by design: false positives cost one lost item; false negatives cost a 0 score.

## 11. Atomicity, concurrency, recovery

- Read-modify-write runs under `fcntl.flock` on `.norma/local/lock`. Every file is written as temp + `fsync` + `os.replace`.
- **`CLAUDE.md` edits:** the CLI verifies the target line's hash and the file's hash under the lock. If either changed, it refuses and reports "changed concurrently". The undo log records (path, before hash, after hash, old line).
- **Corrupt store:** keep `knowledge.json.bak` (the last good copy) and restore from it. Projections can always be regenerated.
- **Several sessions in one repo:** this is safe because of the lock. Ledgers are per session.

## 12. Portability and install

- `/plugin install norma --marketplace <owner>/<repo>`. No configuration and no keys.
- Requirements: macOS or Linux, `python3` ≥ 3.9, and `git` (optional; git conditions degrade to `needs-review`).
- Hooks use **exec form** with `${CLAUDE_PLUGIN_ROOT}`. The project root comes from `CLAUDE_PROJECT_DIR`.
- If `python3` is missing, hooks error non-blockingly and the session continues unaffected. The README states the requirement.

## 13. Feasibility spikes (2026-12-05, Claude Code 2.1.337, `try-plugin` flags, `-p`, haiku)

| # | Question | Result |
|---|---|---|
| S1 | `SessionStart` / `PreToolUse` `additionalContext` reaches the model | ✅ both quoted back verbatim |
| S2 | Path-scoped rules, nested `CLAUDE.md`, rules without `paths`, under `--setting-sources project,local` | ✅ all load; `InstructionsLoaded` reports `session_start`, `nested_traversal`, `path_glob_match` |
| S3 | Extra frontmatter keys in a rule file | ✅ ignored, rule still loads |
| S4 | Rule load timing on Write of a *new* file | ⚠️ loads **after** the write: hence the first-touch gate |
| S5 | `PreToolUse` deny with a reason; `allow` for our own CLI | ✅ the model relayed the reason and alternative; the CLI ran without a prompt |
| S6 | `Stop` `additionalContext` → Claude continues and records before exit; `stop_hook_active` true on the next stop | ✅ the record was written synchronously before `SessionEnd` |
| S7 | Nested model call from a hook; recursion | ✅ `claude -p --settings '{"disableAllHooks":true}'` ≈ 2.8 s (haiku) and suppresses plugin hooks. ❌ `--bare` fails without an API key (subscription login), so it can't be used |
| S8 | `PostToolUseFailure` then `PostToolUse` pairing | ✅ `error` starts with `Exit code N`; the recovery shows as `PostToolUse` |
| S9 | `bin/` on Bash PATH under `--plugin-dir` | ✅ (validator warns that claude.ai refuses `bin/`; irrelevant for Claude Code) |
| — | Instruction files in session scratchpad folders | ⚠️ Claude Code refuses to load them; eval projects must live outside the scratchpad |

## 14. Rejected alternatives

| Option | Why rejected |
|---|---|
| Side-model extractor (`claude -p` from Stop/SessionEnd) | 3 s or more per call on the judges' account. It lacks conversation context unless we pipe the transcript (more secret exposure). Async hooks are killed at `-p` teardown and `SessionEnd` has 1.5 s. |
| Prompt or agent hooks for extraction | They only return `{ok, reason}`, can't write, and agent hooks are slow. |
| Everything in `CLAUDE.md` | No path, task or operation scoping, and it grows without bound. Fails jobs 3 and 5. |
| Canonical store inside rule-file frontmatter | Task, operation and `needs-review` items must not load natively, so the canonical store would be split. Projections stay derived instead. |
| An MCP server as the record interface | Typed input is attractive, but it needs a long-lived stdio JSON-RPC server for one call. The CLI with JSON on stdin plus validation gives the same guarantees. We can revisit after the MVP. |
| Embeddings or a vector index | No dependency budget, no evidence it's needed. Scopes are explicit. |
| Node or TypeScript | Runtime not guaranteed with a native Claude Code install. A build step adds friction. |

## 15. Roadmap (maps to the official jobs; each step ends demoable)

| When (CET) | Increment | Jobs |
|---|---|---|
| Sun AM | Skeleton: manifest, hooks, dispatcher, `store` + `SecretGuard` + tests, `record`, global and path projections | 7 (secrets), 1, 3 |
| Sun PM | Two-phase dedupe and supersession incl. surgical `CLAUDE.md` + undo; task and operation injection; prompt cues + Stop nudge; first-touch gate | 5, 1, 3 |
| Mon AM | Failure journal, recovery pairing, lesson cues; Conditions + Target checks at `SessionStart` and after git commands | 4, 2 |
| Mon PM | Guards, distinct-attempt ledger, escalation, block messages; **eval suite** (headline scenarios §10 + secret traps) on a fixture project | 6, all |
| Tue day | Eval-driven fixes (precision, latency); extensions E1 (repeated failure) → E2 (unused, opportunity-based) → E4 if there's time | ext |
| Tue eve | README (what it writes where; no network calls), `./check`, demo video | hand-in |
| Wed ≤ 09:00 | Buffer only | — |

## 16. Risks and open points

- **Agent compliance with the protocol** is the main risk for job 1. Mitigations: cues, the Stop nudge, the eval suite on the judges' likely models. Fallback if evals show misses: a `claude -p` extractor at `Stop`, behind the recursion guards (S7), for cue-flagged turns only.
- **Judges' model is unknown.** Haiku already followed the protocol in S6. Stronger models should do better.
- **Bash path detection** for guards is best-effort. Edit-tool enforcement is exact.
- **The first-touch gate costs one extra round trip** on the first new file in a scope. It applies only when an unseen path-scoped item matches.
- **Missing `python3`** on the judges' machine would disable the plugin, though fail-open. This is low risk given the git prerequisite.
- **The visible `norma record` Bash calls** in the transcript are a feature for the demo ("what it kept"), but should be terse.
