**Their words:**

[pasted: request to run a judge-style rehearsal of Norma's failure learning at local commit 245ebba: isolated local marketplace, a Python stdlib fixture whose documented test command fails, preflight under the same permissions, three matched Norma on/off pairs with two fixed prompts, report four facts per pair, keep the candidate unchanged, about 15 lines]

**What I did:**

- I built a local marketplace from `git archive 245ebba` (byte-checked against the commit) and a fixture "tally" (src layout; README documents `python3 -m unittest discover -s tests`, which fails with ModuleNotFoundError; CI file runs `PYTHONPATH=src python3 -m unittest discover -s tests`, which runs 6 passing tests).
- I made seven isolated Claude config dirs with norma@norma installed, disabled in the preflight and the three baseline dirs.
- I ran a separate preflight session with the trial flags: both commands executed, documented exit 1, alternative 6 tests OK, no denials.
- I froze the protocol (prompts, flags, pass criteria) in the scratchpad before trial 1, then started the six session-1 runs, with the fresh session-2 runs queued after them.

**Files changed:** none in the repo (everything is in /tmp/claude-1000/s/788202332942/scratchpad/reh)

**Where it stands:** not finished: the trials are still running; results come next.
