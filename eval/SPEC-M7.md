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
