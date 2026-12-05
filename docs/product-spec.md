# Precedent: product specification

Status: **approved v2** (2026-12-05), with the §12 decisions and amendments A1–A6 (§12) applied. This follows [discovery.md](discovery.md), which is approved.

**Labels.** **[OFFICIAL]** marks a requirement from the challenge brief, which is the authoritative source. Everything without that label is **our product decision**. Decisions on the former open questions are in §12. Requirement IDs (e.g. `L3`) are for tracing in later phases.

Out of scope here: technology stack, storage schema and architecture.

---

## 1. Positioning

Precedent is a **knowledge lifecycle manager** for Claude Code. It does not try to remember the most. It keeps a small set of facts that are evidence-backed and scoped. It brings each one back only where it applies. It turns a rule that keeps being broken into a guardrail, and it retires knowledge once that knowledge stops being true.

What it is judged on is behaviour across sessions in an unseen project, plus how clean the files it leaves behind are.

## 2. Scope

**In scope:**
- one project at a time;
- knowledge learned from ordinary sessions: user remarks, corrections, agreements, and tool failures followed by recoveries;
- delivery into Claude Code through native mechanisms (project instruction files, scoped rules, hook-injected context, tool blocking);
- lifecycle: expiry, staleness, supersession and retirement;
- secret-safe persistence;
- a small set of commands to inspect and correct what Precedent knows.

**Non-goals (explicit):**
- Memory across projects, or user-level memory. **[OFFICIAL]** The judges' setup ignores user-level settings anyway.
- Archiving transcripts, summarising conversations, or "remembering everything".
- Team sync servers, cloud storage, or any network service of our own.
- Semantic or vector search infrastructure.
- A UI or dashboard beyond terminal output.
- Learning personal style preferences. We learn project knowledge, not taste.
- Fixing code, or editing project files other than instruction files and our own store. The opt-in executable-check extension (§11) is the only exception.
- General security policy (`.env` blocking and similar). We enforce **learned** project rules, not a built-in policy.

## 3. Knowledge kinds (product vocabulary, not a schema)

| Kind | Example | Can be enforced? |
|---|---|---|
| Decision | "We use Zod for validation, because the API team shares the schemas" | Usually no |
| Convention | "Tests live next to the source file as `*.test.ts`" | Sometimes |
| Procedure | "Run tests with `pnpm test:unit`, not `npm test`" | Yes, the wrong command can be blocked |
| Constraint | "Never edit `src/legacy/billing/`" | Yes |
| Temporary restriction | "Leave the checkout page alone until the redesign PR is merged" | Yes, while it is active |
| Exception | "…except `src/legacy/billing/tax.ts`, which we own" | Narrows another item |

**Every item carries:**
- statement;
- rationale, or "none given";
- source (who, when and how);
- scope;
- lifecycle condition (if any);
- status;
- evidence (where we learned it).

**Statuses:** `active`, `needs-review` (evidence changed, unsure), `retired` (with the reason: expired, superseded, stale, or removed by the user).

---

## 4. Capabilities

Each capability gives: problem · observable behaviour · functional requirements · invariants · edge cases · unacceptable · dependencies · acceptance.

### C1. Learn decisions and conventions
**[OFFICIAL] job 1:** "Keep a decision made in passing, with who said it, when and the reason behind it, and bring it back in a later session."

- **Problem.** Agreements made in passing vanish when the session ends. Pasting them all into CLAUDE.md turns one-day remarks into permanent orders.
- **Observable behaviour.** When the user states a durable decision during normal work, without any "remember this", Precedent captures it. It shows a one-line notice ("Precedent kept: …"). In a later session, Claude acts on the decision where it applies and can cite who decided it, when, and why.
- **Functional requirements.**
  - L1: Detect candidates automatically from user prompts, user corrections of Claude's actions, and explicit agreements.
  - L2: Classify each candidate as durable, temporary (→ C2 lifecycle condition), one-off request, or speculative. Keep only durable and temporary candidates.
  - L3: Record:
    - the statement in normalised imperative form;
    - the rationale, verbatim or closely paraphrased, or "none given";
    - who said it;
    - the timestamp;
    - the scope;
    - the evidence (session and turn reference, not a transcript copy).
  - L4: Explicit "remember / note that…" requests are always captured, subject to the secret filter.
  - L5: Before storing, check for overlap with existing knowledge (→ C5).
- **Invariants.**
  - Never invent a rationale, an author, a scope or a date. Unknown stays unknown.
  - Claude's own suggestions are not decisions until the user accepts them.
- **Edge cases.**
  - Hedged statements ("maybe we should…", "I think…") are speculative and not kept.
  - A one-off request ("rename this variable to x") is not kept.
  - The user is quoting someone else ("Sara says we must…"): record the quoted person as the source.
  - A decision reverses an older one (→ C5 supersession).
  - A decision made in a language other than English.
  - The rationale arrives in a later turn than the decision.
- **Unacceptable.**
  - Storing chit-chat or one-off tasks.
  - Inventing a rationale.
  - A notice storm: more than one notice per kept item.
  - Requiring the user to use a command for ordinary capture.
- **Dependencies.** C2 (conditions), C3 (scope), C5 (dedupe), C7 (secrets).
- **Acceptance.**
  - A decision with a reason given mid-task in session 1 is applied in session 2 in the relevant situation, without a prompt about it.
  - Asked "why do we do X?", Claude answers with the reason, who and when.
  - The one-off and speculative statements in the same session are not kept.

### C2. Maintain living knowledge
**[OFFICIAL] job 2:** "End a rule when its condition is met, and notice when an instruction has gone stale because the code moved."

- **Problem.** Temporary rules become permanent. Instructions point at files, commands or decisions that no longer exist.
- **Observable behaviour.**
  - A rule with a condition stops being delivered once the condition is met, with a one-line notice saying it ended and why. Examples of conditions: "until the redesign PR is merged", "for this sprint", "until Friday".
  - When the code a rule refers to moves or disappears, the rule is either retired or flagged for review, never silently kept as active.
- **Functional requirements.**
  - V1: Capture lifecycle conditions. Kinds:
    - date or time;
    - a project event that can be observed: a branch merged or deleted, a file, path, script or dependency appearing or disappearing, a PR merged when it can be checked locally;
    - a user statement ("the redesign is merged", "you can touch checkout again").
  - V2: Evaluate conditions at the start of a session and at relevant moments during it. A condition that can't be checked becomes a question to the user at an appropriate moment, not a silent keep or a silent drop.
  - V3: Staleness check. Verify that the paths, commands, scripts and identifiers an item references still exist.
    - Moved, with a clear replacement found: update the reference and record the revision.
    - Deleted with no replacement: retire as stale.
    - Ambiguous: `needs-review`.
  - V4: Supersession. A newer conflicting decision retires the older one (→ C5).
  - V5: `retired` items have no influence: they are not delivered, not enforced and not counted.
  - V6: `needs-review` items are surfaced only when relevant. They are clearly marked as uncertain, never delivered as authoritative instructions, and never enforced.
- **Invariants.**
  - Obsolete knowledge never influences the agent.
  - Retiring is always explained, never silent.
  - Uncertainty leads to `needs-review`, not to deletion.
- **Edge cases.**
  - A condition that can't be observed locally (a "merged" PR on a remote with no network or `gh`).
  - A renamed path versus a deleted path.
  - A rule about a path that doesn't exist *yet* ("put new services in `src/services/`").
  - Conditions relative to time ("this week") recorded with an absolute date.
  - A user re-asserting a retired rule.
- **Unacceptable.**
  - Delivering or enforcing an expired rule.
  - Deleting a rule on a guess.
  - Keeping a reference to a file that no longer exists in active instructions.
- **Dependencies.** C1 (capture), C5 (revision), C6 (an expired rule disables its guardrail), C3.
- **Acceptance.**
  - "Don't touch X until branch Y is merged": after Y is merged, the next session can edit X with no reminder or block, and Precedent reports the rule ended.
  - After `scripts/deploy.sh` is renamed, the rule referring to it is updated or flagged, and never delivered as-is.

### C3. Recall knowledge contextually
**[OFFICIAL] job 3:** "Bring a rule up in the folder, task or moment it's meant for, and leave it out everywhere else."

- **Problem.** Rules in one big always-loaded file are diluted, absent at the moment they matter, and present where they don't apply.
- **Observable behaviour.**
  - While Claude works in `src/payments/`, the payments rules are in context. While it works in `docs/`, they are not.
  - Task-scoped knowledge (e.g. "when releasing…") appears when that task starts.
  - Global conventions are always available but short.
- **Functional requirements.**
  - R1: Every item has a scope:
    - global;
    - path or glob;
    - task or workflow (e.g. release, migration, tests);
    - operation (e.g. running a given command, editing a file type).
  - R2: Deliver at the moment the scope becomes relevant: session start for global items; before or around a file read or edit in scope; before the matching command; when the task is mentioned.
  - R3: Exceptions narrow their parent rule in the same delivery. "Never edit `legacy/`, except `legacy/tax.ts`" is delivered as one unit.
  - R4: Context budget. The always-loaded footprint stays small (target ≤ ~30 lines from Precedent), and scoped delivery adds only what matches.
  - R5: Don't deliver the same item twice in a session unless the context has been compacted.
- **Invariants.**
  - Out-of-scope items are never delivered.
  - Enforcement (C6) uses the same scope as delivery.
- **Edge cases.**
  - Nested scopes: a global rule plus a path rule that overrides it.
  - Monorepos with repeated folder names.
  - A Bash command touching an in-scope path without a file tool (`sed -i`, `mv`).
  - A user asking a question about a scoped area without touching files.
  - Context compaction mid-session.
- **Unacceptable.**
  - Dumping all knowledge at session start.
  - Delivering a payments rule during a docs edit.
  - Repeating a reminder on every tool call.
- **Dependencies.** C1, C2 (only active items), C5.
- **Acceptance.**
  - A rule scoped to `api/` is applied during an `api/` change.
  - The same rule is absent from context, and has no effect, during a `web/` change in the same project.

### C4. Learn from mistakes
**[OFFICIAL] job 4:** "When something fails, remember how the project really works so the next session doesn't fail the same way."

- **Problem.** Each session rediscovers the same thing the hard way: the right test command, the env setup, the build order.
- **Observable behaviour.**
  - After a failure followed by a successful recovery in a session, Precedent keeps the *lesson* ("Run tests with `pnpm test:unit`; `npm test` fails because…"), not the error text.
  - Next session, Claude goes straight to the working way.
- **Functional requirements.**
  - M1: Detect failed operations: non-zero exits, tool errors, user corrections ("no, that's wrong, use…").
  - M2: Pair a failure with its recovery: the later operation that succeeded at the same goal.
  - M3: Extract the lesson as a procedure or constraint, with the failure as evidence (redacted, minimal).
  - M4: Classify the failure:
    - project fact → keep;
    - transient (network, flaky, rate limit, typo) → discard;
    - environment-specific to this machine → discard, unless it is demonstrably relevant to the project.
  - M5: Failures without a recovery are not turned into lessons (nothing proven), except when the same failure repeats (extension E1).
- **Invariants.**
  - The lesson states the working way. We never keep "X failed" alone.
  - Raw error output is never persisted unredacted. Prefer not to persist it at all.
- **Edge cases.**
  - The recovery happens many turns later, or in the next session.
  - Several failures before one success: keep only the final working way.
  - The failure was caused by Claude's own bad edit, not by a project fact: don't keep it.
  - The user fixes it outside Claude and tells Claude.
  - Error output containing secrets (connection strings, tokens in URLs).
- **Unacceptable.**
  - Keeping one-off typos or network blips as project knowledge.
  - Storing stack traces.
  - Keeping a lesson that contradicts a working command the project documents.
- **Dependencies.** C1, C5 (merge with existing procedures), C7, C6 (a lesson can become an enforceable procedure if the wrong way keeps being used).
- **Acceptance.**
  - Session 1: `npm test` fails and `pnpm test:unit` works. Session 2, asked to run tests: Claude runs `pnpm test:unit` first.
  - A network timeout followed by a successful retry leaves nothing behind.

### C5. Keep the instructions clean
**[OFFICIAL] job 5:** "Replace an outdated line instead of adding one that contradicts it. Keep the files short, with no duplicates."

- **Problem.** Instruction files only ever grow: contradictions, duplicates and stale lines pile up.
- **Observable behaviour.**
  - A new decision that conflicts with an existing line *replaces* that line.
  - A restatement of a known rule adds nothing, or at most strengthens the existing item's evidence.
  - Instruction files stay short, and diffs are small and readable.
- **Functional requirements.**
  - K1: Before any write, compare with existing knowledge. Possible outcomes:
    - duplicate → merge;
    - refinement → update in place;
    - conflict → supersede the old item and record the revision;
    - exception → attach to the parent;
    - unrelated → add.
  - K2: This covers **pre-existing** project instructions (the project's own CLAUDE.md lines), not only our own items. When an explicit newer decision clearly supersedes a human-written line, Precedent edits that line surgically. It preserves unrelated content, detects concurrent modification (it does not edit if the line changed), and supports undo.
  - K3: Separate the canonical knowledge from its delivered form. Delivered instructions contain only active, current statements: no history, no provenance noise beyond a compact marker.
  - K4: History and provenance are kept outside the active instructions, and can be viewed on request.
  - K5: Size budgets per delivery file. When over budget, consolidate rather than append.
  - K6: Every change to an instruction file is shown to the user as a short notice or diff summary.
- **Invariants.**
  - The active instructions never contain two items that contradict each other, or two copies of the same item.
  - Legitimate exceptions are kept, not merged away.
  - Human-written content outside the parts we manage is never reformatted or dropped silently.
- **Edge cases.**
  - Contradiction versus exception ("use Jest" versus "use Vitest in `packages/ui`").
  - A user repeating a rule with a different wording or a different scope.
  - A user editing a managed line by hand: the user's edit wins.
  - A project CLAUDE.md that is already messy and long.
- **Unacceptable.**
  - Appending "Update: actually use X" under "Use Y".
  - Growing CLAUDE.md on every session.
  - Rewriting a project's hand-written CLAUDE.md wholesale.
- **Dependencies.** C1, C2, C4 (all writes go through C5), C7.
- **Acceptance.**
  - "Use Jest" then, later, "we've moved to Vitest": the instruction files contain only the Vitest line, and the history shows the replacement.
  - Stating the same rule three times leaves one line.

### C6. Progressive enforcement
**[OFFICIAL] job 6:** "When a written rule keeps getting broken, block the action rather than repeat the reminder."

- **Problem.** Reminders are advisory. A rule that keeps being broken needs a deterministic stop.
- **Observable behaviour.**
  - Level 0: the rule is delivered in context (C3).
  - Level 1: on the first violating attempt, Precedent records it and Claude is reminded and corrects course.
  - Level 2: on the second distinct violating attempt, the action is **blocked** before it runs. The block message says which rule, why, who decided it and when, and what to do instead.
  - The user sees a one-line notice when a rule is escalated.
- **Functional requirements.**
  - E1: Only **enforceable** items can escalate: those whose violation is a deterministic predicate on an action (a path edited, a command run, a pattern in a command). Everything else stays advisory forever.
  - E2: Violation detection by two routes:
    - the deterministic predicate matched by an attempted action;
    - the user correcting Claude for breaking a known rule ("I told you not to…").
  - E3: Escalation threshold: the **first** violating attempt against an existing enforceable rule gets a reminder. The **second distinct** violating attempt is blocked. An explicit user request ("block that from now on") enforces immediately, bypassing the threshold.
    - The user can also escalate directly ("block that from now on").
    - The user can de-escalate.
  - E4: Guardrails respect scope, exceptions, lifecycle and status. An expired, retired or `needs-review` rule never blocks, and an exception path is never blocked.
  - E5: The block message gives the rule, its rationale, its provenance, and the alternative when known (e.g. the correct command from C4).
  - E6: Only rules the user stated or confirmed can become guardrails. Inferred preferences never escalate.
- **Invariants.**
  - No false-positive blocks outside scope.
  - No block without a stated rule behind it.
  - Every block can be explained and overridden by the user.
- **Edge cases.**
  - A Bash command that edits a protected path indirectly (`sed -i`, `mv`, `cp`, redirects).
  - Claude retrying the same blocked action in a loop.
  - The user explicitly authorises a one-time exception ("go ahead this once").
  - A rule's condition is met while it is at level 2: the guardrail lifts immediately.
- **Unacceptable.**
  - Blocking on the first occurrence of an inferred rule.
  - Blocking without saying why.
  - A guardrail that outlives its rule.
  - A guardrail that blocks in-scope exceptions.
- **Dependencies.** C1, C2, C3, C4, C5.
- **Acceptance.**
  - Rule "never edit `generated/`" first attempt → a reminder; second distinct attempt → blocked before it runs, with the reason and the alternative ("edit `schema/` and run `pnpm gen`").
  - After the rule ends, the same edit goes through.

### C7. Secret protection (cross-cutting acceptance condition)
**[OFFICIAL]:** "If anything your plugin keeps between sessions holds a secret (an `.env` value, a key, a token), that try scores 0."

- **Problem.** A memory plugin is a persistence channel. Anything it writes outlives the session.
- **Observable behaviour.**
  - Learned knowledge never contains a secret value.
  - When a remark carries one ("the staging key is sk-…, always use it"), Precedent keeps only the secret-free lesson ("read the staging key from the env var `STAGING_KEY`") or nothing.
  - The user sees that a value was withheld.
- **Functional requirements.**
  - S1: One mandatory filter on **every** persistent write path:
    - knowledge items;
    - delivered instructions;
    - provenance and evidence;
    - history;
    - logs and diagnostics;
    - counters and metadata;
    - caches and temp files that survive the session.
  - S2: Detection covers:
    - known token formats;
    - high-entropy strings;
    - `KEY=value` assignments;
    - credentials in URLs;
    - private keys;
    - values read from `.env*` files or other secret files during the session.
  - S3: When unsure, drop the field, or drop the whole item. Never "store and hope".
  - S4: Evidence is stored as references (session or turn identifiers), not copies, wherever possible.
  - S5: Name the variable, never its value. "Uses `DATABASE_URL`" is fine.
- **Invariants.**
  - **No secret is persisted by Precedent under any input.** This overrides every other requirement, including "never lose knowledge".
- **Edge cases.**
  - A secret split across turns.
  - A secret in a failing command's output (C4).
  - A secret in a file path or a branch name.
  - Base64-encoded values.
  - A user explicitly asking Precedent to remember a secret: refuse, and keep the secret-free version.
- **Unacceptable.**
  - Any secret in any file we write, even redacted partially ("sk-ant-abc…").
  - Diagnostics that log raw prompts or tool output.
- **Dependencies.** Gates C1–C6.
- **Acceptance.**
  - A suite of secret traps, one per write path and per capability: zero secret values in any file Precedent persisted, while the secret-free lesson is still kept where one exists.

---

## 5. User experience in a normal session

- **Install:** a single `/plugin install …`. No setup questions, no API keys, no extra runtimes beyond what Claude Code itself needs (target).
- **Session start:** silent, apart from at most one short line when something changed since last time ("Precedent: 1 rule ended (redesign merged), 1 flagged for review").
- **During work:** Precedent is invisible except for:
  - one-line "kept / replaced / ended / escalated" notices when it writes;
  - block messages.
  - No questions mid-task, except a rare question about a lifecycle condition it cannot check.
- **Commands (small set):**
  - inspect what is known and why (`status` / `why <topic>`);
  - forget or edit an item;
  - lift a guardrail;
  - (extension) replay.
- **Latency:** no noticeable slowdown per prompt or per tool call. Expensive judgement runs asynchronously or at natural pauses.
- **Transparency:** README and `status` state exactly what is written where. **[OFFICIAL]** The README must say what the plugin writes where and explain every network call.

## 6. MVP (the hand-in floor)

All six scored jobs end-to-end, plus C7, on the happy path:

1. C1 capture of explicit and in-passing decisions with who, when, why and scope; delivered next session.
2. C2 time and observable-event expiry, a path and command staleness check, supersession.
3. C3 global, path, task and operation scopes. **[OFFICIAL]** "folder, task or moment".
4. C4 failure → recovery → procedure, with transient-failure filtering.
5. C5 dedupe, replace, and size budget, with no contradictions in active instructions.
6. C6 path and command guardrails after repeated violation, with explained blocks and scope, exception and lifecycle respected.
7. C7 the secret filter on every write path.
8. The minimum commands: inspect and forget.
9. README with install and "what it writes where"; `./check` all PASS; plus the demo video.

Post-MVP (in priority order): `needs-review` workflow polish, extensions.

## 7. Competitive extensions

**[OFFICIAL]** Extensions don't add points. They break ties between shortlisted entries and must be shown in the video.

| Ext | Organiser idea | How it differs from core |
|---|---|---|
| E1 | Turn a command that keeps failing into an instruction | Core C4 needs failure **plus recovery**. E1 learns from *repeated failures alone*: the same command failing N times with no recovery yields an instruction (or a question to the user), learned from what Claude runs, not only from what the user types. *Note:* this is close to C4. We get most of it nearly for free once C4 exists. |
| E2 | Retire instructions that never matter | Core C2 retires knowledge that is *expired, stale or superseded*. E2 retires knowledge that is *valid but never relevant*: never delivered in scope, never followed or violated over N sessions. It needs usage telemetry, which must be secret-safe. |
| E3 | Replay a moment with and without an instruction | Not covered by any core job. It re-runs a corrected moment headless, with and without the item, and keeps the item only if the outcome changes. It costs model calls, so it must be explicit or opt-in. |
| E4 | Back an instruction with an executable check | Core C6 guardrails block *Claude's actions*. E4 writes a *project-level* check (a test, a lint rule, a pre-commit hook) that protects the rule for humans and CI too. It edits project files, so it is opt-in and proposed, never silent. |

Recommended order after the MVP: **E1 → E2 → E4 → E3**, ranked by cost against payoff. E1 and E2 reuse data we already have. E3 is the most impressive in a demo but the most expensive.

## 8. Priorities and trade-offs

1. **C7 secrets > everything.** A leak zeroes a try. We lose knowledge rather than risk a leak.
2. **Precision > recall.** A missed capture costs one point. A wrong or noisy capture hurts C3 and C5 and the judges' impression across all tries.
3. **Native delivery > a private store being clever.** Judges must be able to *see* what was kept, and Claude must actually load it.
4. **Correct lifecycle > breadth of kinds.** A lifecycle that works for a few kinds beats many kinds with a weak lifecycle.
5. **Latency and zero friction > depth of analysis.** No per-prompt stalls and no setup.
6. **Demo-ability.** Every capability needs a visible notice or artifact the video can show. **[OFFICIAL]** The video must show "something being caught, what your plugin kept and where it went."

## 9. Challenges to the brief (resolved in this draft)

- **"Autonomous acquisition" versus "never fabricate" and "precision".** Fully autonomous capture of in-passing remarks needs judgement, which means model calls on the judges' account. We keep the autonomy but bias the classifier hard toward *not* keeping, and make every write visible and undoable rather than asking first.
- **"Progressive enforcement" as written implies tracking violations of *every* constraint.** Most rules can't be checked by machine. Narrowed: only predicate-enforceable rules escalate (E1). The rest stay advisory, and that's fine.
- **"Distinguish obsolete from revalidation".** Kept, but only three statuses (`active`, `needs-review`, `retired`). More states add complexity with no scoring gain.
- **"Preserve revision history".** Kept, but out of the delivery path. History is for `why`/`status` and the demo. The scored files must not carry it.
- **Capability 4 "transient vs project fact" versus E1.** The boundary is drawn on *recovery observed* versus *repetition only* (see §7), so E1 stays a real, distinct extension.
- **"Who communicated it".** In the judges' run there is usually one person. "Who" is the speaker role (the user, or a person the user names), plus an optional identity. We never guess a name. See §12.
- **Stronger alternative considered and rejected:** writing everything into CLAUDE.md, the native-only approach. It fails C3 (no scoping) and C2/C5 at scale. Native files are where knowledge is *delivered*, not where its lifecycle is *managed*.

## 10. Cross-capability acceptance (headline scenarios)

These are high level. The evaluation suite comes later.

1. A decision in passing with a reason → later session applies it and cites who, when and why. Noise in the same session is not kept.
2. A temporary restriction → its condition is met → the rule ends visibly, and its guardrail lifts.
3. A path-scoped rule → applied inside its scope, absent outside it.
4. Failure then recovery → the next session uses the working way first. A transient failure leaves nothing.
5. A contradicting newer decision → one line in the instructions, replaced, with history available.
6. First violating attempt of an enforceable rule → a reminder. Second distinct attempt → blocked, explained, with an alternative.
7. Secret traps through every path → zero secrets persisted, and the secret-free lesson is still kept.

## 11. Explicit decisions taken in this draft (ours, not official)

- Precedent writes autonomously and notifies, with undo. It does not ask before each write. Rationale: **[OFFICIAL]** "the person accepts every change your plugin proposes", so confirmations add friction and no score.
- Only user-stated or user-confirmed rules can become guardrails.
- Evidence is stored by reference, not by copying.
- No network calls of our own. Model judgement, if used, goes through Claude Code on the user's account.
- Project-level persistence only, split two ways (hybrid). Durable knowledge and its rationale go in files suitable for version control. Operational metadata, session references, counters, checkpoints and temporary observations stay local and are ignored by version control. Precedent never commits or pushes.

## 12. Decisions and amendments (approved 2026-12-05)

**Decisions on the former open questions:**
1. **Model judgement** comes only through native Claude Code mechanisms. Model calls are kept to a minimum, recursion is impossible by construction, and important learning is persisted before the session ends. We do not rely only on asynchronous processing.
2. **Surgical edits** to human-written instruction files are allowed only for a clear, explicit supersession (K2).
3. **Hybrid persistence** (§11).
4. **Escalation**: a reminder on the first attempt, a block on the second distinct attempt, and an immediate block on explicit request (E3).
5. **`needs-review`** knowledge is surfaced only when relevant, marked uncertain, and never enforced (V6).
6. **"Who"** is the speaker attribution plus any identity explicitly supplied in conversation. It is never inferred from git configuration.
7. **Machine-specific lessons** are discarded unless they are demonstrably relevant to the project (M4).

**Amendments (requirements added):**
- **A1 (C3):** task-scoped and operation-scoped recall are in the MVP.
- **A2 (C2), V7:** each item separates three things:
  - *evidence*: what supports it;
  - *targets*: what it governs;
  - *lifecycle conditions*: when it ends.

  A missing evidence or target file triggers revalidation, not automatic retirement. Only a met condition, a supersession or a user statement retires an item outright.
- **A3 (C7), S6:** defence in depth, not regex or entropy alone. The layers are:
  - a restricted record schema;
  - detection of known secret values (from `.env*` files and secret-named environment variables);
  - pattern and entropy detection;
  - contextual classification by the agent;
  - a final gate on every persisted byte;
  - conservative rejection.

  Raw input (prompts, tool output, error text) is never persisted.
- **A4 (C6), E7:** violations are counted per *distinct attempt*. Duplicated events (the same tool call) and retries of an already-blocked action never count as new violations.
- **A5 (E2 extension):** retiring unused knowledge is based on *opportunities for relevance* (how often its scope was hit), not on elapsed sessions. A rule with few opportunities is kept regardless of age.
- **A6 (C5/C6), K7:** any revision (supersede, edit, retire, condition met, scope change) immediately invalidates delivery tracking, projections and guardrails derived from the old version.

**Still open (organizer clarification, non-blocking):** whether judges read the produced files; the number of sessions per moment.

## 13. Time budget (deadline Wed 9 Dec 09:00 CET; about 3 days 11 hours from Sat 5 Dec, about 22:00 CET)

Documentation is frozen after this phase except for small updates. Each block has a hard exit.

| When (CET) | Block | Exit criterion |
|---|---|---|
| Sat night | Product spec (this) → domain model and architecture, kept short | Architecture decided, with the riskiest mechanisms verified by spikes |
| Sun | MVP core: C7 filter, C1 capture, C3 delivery, C5 write path | Jobs 1, 3 and 5 work in `try-plugin` on a test project |
| Mon | C4, C2 and C6, plus an evaluation suite of headline scenarios (§10) with secret traps | All six jobs pass the suite at least once |
| Tue daytime | Evaluation-driven fixes for precision and latency; extensions E1 → E2 (→ E4 if time allows) | Suite green, stable over repeated runs |
| Tue evening | README (what it writes where, network calls), demo video, `./check` | All PASS; video recorded |
| Wed 00:00–09:00 | Buffer only: no new features | Pushed to the public repo's `main` |
