# The working agent is the extractor; no side-model calls in the MVP

Semantic judgement (is this durable? what is the lesson? does it supersede that line?) is made by the Claude session already doing the work. It already holds the conversation, the speaker and the reason. Precedent supplies deterministic cues, a session-start protocol, a Stop-hook safety net and a validated `precedent record` CLI. Records are persisted synchronously, before the session can end, and recursion is impossible because nothing spawns a model.

**Considered options:**
- A `claude -p` extractor at Stop or SessionEnd: about 3 s per call, lacks context unless we pipe the transcript (more secret exposure), and is killed at teardown.
- Prompt or agent hooks: they return only `{ok, reason}`.

We keep the extractor as a fallback, behind `disableAllHooks` and `PRECEDENT_CHILD=1`, if evals show the agent misses cues.
