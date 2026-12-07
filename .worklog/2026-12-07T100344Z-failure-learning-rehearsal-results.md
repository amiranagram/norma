**Their words:**

(no new messages since the last entry; this turn reported the results of the rehearsal they requested)

**What I did:**

- I let all twelve sessions finish (three pairs, Norma on/off, session 1 then a fresh "Run the tests." session). Every session exited 0. I made no re-runs and no prompt edits.
- I parsed the stream-json transcripts, Norma's stores and session ledgers. All three Norma copies stored an accurate observed procedure (`PYTHONPATH=src python3 -m unittest discover -s tests -v`, don't use the README command) through a lesson cue Norma opened. In session 2 all three ran the working command first, in 1 tool call.
- Baselines' first session-2 test command: the working one in off1 and off3 (found through ci.yml), the documented one (failed) in off2.
- I noted that every Norma session 1 ran the documented command as `...; cat ci.yml`. The Bash call exited 0; Norma journaled the failure from Claude Code's hiddenRunFailure flag. off2's session 1 had one permission denial (`echo EXIT $?`) followed by a clean failing run.
- Offline, on a separate copy, I reproduced the session-2 prompt injection. I also found that `outcome()` treats an env-prefixed unittest run (`PYTHONPATH=src python3 -m unittest`) as passed without checking its test count, because the RUNNER regex misses the prefix. No trial was affected. I did not fix it.
- The source, tests, README and CI were untouched in every copy.

**Files changed:** none in the repo; fixture, configs, protocol and transcripts are in /tmp/claude-1000/s/788202332942/scratchpad/reh

**Where it stands:** done: results reported; the env-prefix verification gap and the `;`-chain attribution are noted but not fixed, as asked.
