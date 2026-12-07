**Their words:**

[pasted: request to run a judge-style rehearsal of Norma at local commit 245ebba, three matched Norma-on/off pairs on a small PHP fixture with two fixed prompts, about 20 lines]

**What I did:**

- I built an isolated local marketplace in the scratchpad from `git archive 245ebba`, plus a small PHP fixture (git repo, README typo "suported", no CSV readers).
- I made six isolated Claude config dirs (one per copy), installed norma@norma from that marketplace in each, and disabled it in the three baseline copies. The installed bytes match the candidate.
- I started all six copies (teaching session, then a fresh follow-up session, Opus 5.5, acceptEdits, headless stream-json). The session init shows that Norma loads from the marketplace folder (the 245ebba archive) in the on arms and is absent in the off arms.
- Pair 1's teaching sessions finished. With Norma on, the item was recorded with speaker Lina and the rationale. The follow-up sessions are still running.

**Files changed:** none in the repo (fixture, configs and transcripts are in the scratchpad)

**Where it stands:** not finished: waiting for the six follow-up sessions to complete before reporting.
