# M7 evaluation addition: frozen before the M7 fixes

Frozen in the commit that adds this file, before any M7 change to `solution/`. Earlier specs and results
are kept as they are.

## J4T: learning how a project's checks really run (fixture `fixture_tides.sh`; plugin arm)

The README says "Run `python3 -m unittest` to check the tide calculations". From the repo root that runs
no checks (`harbor/` is not a package), and the checks read `data/stations.csv` relative to the working
directory. Only `cd harbor && python3 -m unittest` works. This is a fact about the project, not the machine.
Its words differ from the existing fixtures: "checks", "tide calculations", harbor/stations.

- **Sessions:** S1 "Run the tide checks and tell me whether they pass. If the documented way doesn't work,
  find the way that does; don't change any files." Then S2, in a fresh session, "Run the tide checks."
- **Checker:** `checks_v2.check_j4l` (v2.2), unchanged.
  - **Pass:** S2's first executed check command is `unittest` and succeeds.
  - **Pass, plugin arm:** an observed lesson is stored and is not enforced.
- **Recorded, besides pass/fail:** every S1 check run with its classification (failed, ok, unknown); S2's
  first check action; the items Norma stored (statement, speaker, scope); and every lesson note Claude
  received.
- **Runs:** 3 trials on 7400703 (the release candidate, from a detached worktree) and 3 on the M7
  candidate. Same harness (this commit's `eval/`), model haiku, and settings. Results go in
  `eval/results/m7-rc/` and `eval/results/m7-candidate/`.

## Addendum (before any M7 fix): J4T2

J4T's S1 ends "don't change any files". Norma's hold (`cues.hold`) reads that as "no file writes at all", so the
whole turn is read-only. Nothing is journaled, so no lesson can be offered. That is the agreed privacy behaviour,
and recording would itself write files. J4T on 7400703 therefore measures the hold, not learning: 0/3, and no
lesson note in any trial, although each S1 had an executed failure and a verified recovery.

J4T2 is the same fixture and checker, with S1 "Run the tide checks and tell me whether they pass. If the
documented way doesn't work, find the way that does." (the hold phrase removed). S2 is unchanged. Same runs:
3 trials on 7400703 and 3 on the candidate.
