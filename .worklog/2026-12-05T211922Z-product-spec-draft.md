# Product spec draft

**Their words:**

[pasted: approval of the discovery report, and a request for a concise product requirements document for Precedent. It covers seven capabilities (learn decisions, living knowledge, contextual recall, learn from mistakes, clean instructions, progressive enforcement, secret protection). For each it asks for problem, behaviour, requirements, invariants, edge cases, unacceptable behaviour, dependencies and acceptance. It also asks for scope, non-goals, UX, MVP, extensions, priorities and ambiguities. Persist discovery and spec in project docs. No stack, schema, architecture or eval suite yet. About 120 lines.]

[pasted, sent mid-task: timeline correction. The hackathon started 4 Dec and ends 9 Dec 09:00 CET, about 3 days 11 hours left. Minimise documentation overhead, prioritise the six scored capabilities, and reserve time for evaluation, optimisation, extensions and submission. About 6 lines.]

**What I did:**
- I saved the approved discovery report as `docs/discovery.md`, from the reply I wrote last turn, with a status header added.
- I wrote `docs/product-spec.md` with:
  - positioning, scope and non-goals;
  - knowledge kinds;
  - the seven capabilities with requirement IDs, invariants, edge cases and acceptance;
  - UX, MVP, the four extensions set apart from core;
  - priorities, challenges to the brief, decisions taken, and open questions.
- After the timeline correction, I added a time budget section (§13) to the spec.
- I added a one-line pointer to the docs in `CLAUDE.md`, outside the work-log section, which I left untouched.
- I chose no stack, schema or architecture, and built no evaluation suite.

**Files changed:** `docs/discovery.md`, `docs/product-spec.md`, `CLAUDE.md` (one line added above the work-log section), this entry

**Where it stands:** Draft done. Waiting for them to answer the open decisions in spec §12 before domain modelling and architecture.
