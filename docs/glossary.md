# Precedent

Precedent keeps a small, evidence-backed body of project knowledge for Claude Code. It brings that knowledge back only where it applies, enforces rules that keep being broken, and retires knowledge that stops being true.

## Knowledge

**Item**:
One durable piece of project knowledge. Its kind is decision, convention, procedure or constraint. It has a **Statement**, an optional **Rationale**, **Provenance**, a **Scope**, and a **Status**. It may also have **Conditions**, **Targets**, **Evidence** and a **Guard**.
_Avoid_: memory, note, fact, entry

**Statement**:
The one-line, imperative form of an **Item**, as it is delivered to Claude.
_Avoid_: text, content

**Rationale**:
The reason behind an **Item**, as given by its source, or "none given". It is never inferred.
_Avoid_: justification, explanation

**Provenance**:
Who stated an **Item** (the user, a person the user named, or an observation), when, and how it was learned. Identity is recorded only when someone supplies it explicitly.
_Avoid_: metadata, author

**Exception**:
An **Item** that narrows another **Item** (its parent) within a smaller **Scope**. It is always delivered and enforced together with its parent.
_Avoid_: override, carve-out

**Revision**:
A recorded change to an **Item**: an edit, a **Supersession**, a retirement or an escalation. Every revision makes earlier **Deliveries** and **Guards** built from the old version invalid.
_Avoid_: version, update

**Supersession**:
A **Revision** in which a newer **Item** replaces an older one that contradicts it. A human-written line in an instruction file can also be superseded.
_Avoid_: override, replacement

## Lifecycle

**Status**:
`active`, `needs-review` (uncertain: surfaced only with a caveat and never enforced), or `retired` (no influence at all; the reason is kept).
_Avoid_: state, enabled

**Condition**:
An observable fact that ends an **Item** when it becomes true: a date passing, a branch being merged, a path appearing or disappearing, or the user saying so.
_Avoid_: expiry, TTL

**Target**:
Something an **Item** governs, such as a path, a command or a script. A **Target** that moves or disappears sends the **Item** to revalidation.
_Avoid_: reference, subject

**Evidence**:
What supports an **Item**: a stated remark, a **Lesson** pair, or a file or commit. Evidence is stored by reference and never as raw text.
_Avoid_: source, proof

## Recall

**Scope**:
Where an **Item** applies: global, a set of paths, a task (named by trigger words), or an operation (a command pattern). An empty scope means global.
_Avoid_: context, area

**Delivery**:
Putting an **Item** into Claude's context. It happens either through a **Projection** that Claude Code loads natively, or through an **Injection**.
_Avoid_: recall, retrieval, loading

**Projection**:
A native instruction file generated from active **Items**: a rule file, global or path-scoped, or a superseded line in `CLAUDE.md`.
_Avoid_: export, render

**Injection**:
A **Delivery** made by a hook at the moment the **Scope** matches. It is used for task, operation, `needs-review` and first-touch delivery.
_Avoid_: reminder, prompt

**Opportunity**:
A moment when an **Item**'s **Scope** was relevant, whether or not the **Item** changed anything. Opportunities decide whether an **Item** is unused.
_Avoid_: usage, hit

## Learning

**Cue**:
A signal that a moment may hold knowledge worth keeping. Kinds: a prompt cue (wording that suggests a decision or correction), a **Lesson** pair, or an explicit request. The working agent decides whether a cue becomes an **Item**.
_Avoid_: trigger, candidate

**Failure**:
An **Action** that failed for a reason that might be about the project, not a transient one.
_Avoid_: error

**Recovery**:
A later successful **Action** aimed at the same goal as a **Failure**.

**Lesson**:
A procedure or constraint **Item** extracted from a **Failure** and its **Recovery**. It states the working way, and the failing way to avoid.
_Avoid_: error memory

## Enforcement

**Action**:
An attempted tool call in normalised form: what kind it is (an edit or a command), the paths it touches, and the command it runs.

**Guard**:
A deterministic predicate on **Actions** that an enforceable **Item** carries, plus the alternative to suggest. Only an **Item** the user stated or confirmed can have one.
_Avoid_: guardrail, policy, hook

**Violation**:
A distinct **Action** that matches an active **Guard** and falls outside its **Exceptions**. Duplicate events and retries of an already-blocked **Action** are not new violations.
_Avoid_: breach, infraction

**Escalation**:
The **Revision** that turns a **Guard** from reminding to blocking. It happens on the second **Violation**, or at once on an explicit request.

## Safety

**Secret**:
Any credential value: an `.env` value, a key, a token, a password, or a credential inside a URL. A secret's name may be kept; its value never.
_Avoid_: sensitive data
