# Domain model, architecture and feasibility spikes

**Their words:**

[pasted: approval of the product spec with decisions on all seven open questions and six amendments (task/operation scope in the MVP; separating evidence, targets and conditions; secret defence in depth; distinct violations; opportunity-based retirement; revisions invalidating delivery and guards). It asks to mark the spec approved, then do domain modelling and technical architecture together:
- use the Matt Pocock skills, and check whether they are installed through the plugin mechanism;
- read the official hooks, plugins and memory docs;
- run small disposable spikes;
- deliver a glossary, architecture, hook strategy, semantic-learning and secret-protection design, spike results, decisions, roadmap and risks.

No production code until approval. About 150 lines.]

**What I did:**
- I applied every decision and amendment to `docs/product-spec.md`, fixed the escalation acceptance criteria, moved task and operation scope into the MVP, and marked the spec approved v2.
- I checked the Matt Pocock skills:
  - they are in the official marketplace as `mattpocock-skills`, but not installed or enabled here, so they can't be invoked;
  - I read the `domain-modeling` and `codebase-design` skills from their GitHub repo instead and followed their formats (glossary, one-paragraph ADRs, deep modules and seams).
- I read the official hooks, plugin-manifest and memory docs.
- I built a throwaway spike plugin in the session scratchpad and ran about 10 headless `claude -p` sessions on haiku with the `try-plugin` flags. Results are in `docs/architecture.md` §13.
  - Instruction files don't load from scratchpad folders, so I copied the test project to a temporary folder outside it and deleted it afterwards.
- I wrote `docs/glossary.md`, `docs/architecture.md`, and four ADRs in `docs/adr/`.
- I updated the docs pointer line in `CLAUDE.md`; the work-log section is untouched.
- I wrote no production code in `solution/`.

**Files changed:** `docs/product-spec.md`, `docs/glossary.md`, `docs/architecture.md`, `docs/adr/0001-python-stdlib-runtime.md`, `docs/adr/0002-working-agent-is-the-extractor.md`, `docs/adr/0003-canonical-store-and-native-projections.md`, `docs/adr/0004-single-secret-gated-write-path.md`, `CLAUDE.md` (pointer line), this entry

**Where it stands:** The architecture is proposed and waiting for their approval before implementation starts. Nothing is committed yet.
