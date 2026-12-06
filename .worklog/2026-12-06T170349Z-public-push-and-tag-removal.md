# Public push and tag removal

**Their words:**

push but do not create any tags, moreover, delete any created tags from earlier

**What I did:**

- I listed the tags. There was one, `pre-rebase/d9b8390`, locally and on the public remote (amiranagram/norma); the starter repo (origin) had none. No branch contains d9b8390, so the tag was its only reference. Before deleting it I saved it to a git bundle in the session scratchpad.
- I pushed dev's `cbdc626` (release candidate 0.3.1) to the public master as a fast-forward from 7400703, without tags. I did not push to the starter repo.
- I deleted `pre-rebase/d9b8390` from the public remote and locally. No tags remain in either place.

**Files changed:**

This entry only (left uncommitted in the main checkout).

**Where it stands:**

Done. The submission video and committing the uncommitted work-log entries remain for hand-in.
