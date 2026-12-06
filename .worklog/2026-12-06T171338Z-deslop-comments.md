**Their words:**
no. next, we need to deslopify comments

make sure that we do not reference any development steps or anything that's not neccessary context. keep the comments small and meaningful.

(The second message came after they interrupted me while I was extracting comments.)

**What I did:** I pulled every comment and docstring in `solution/norma` (244) into a scratch file and read them all. With exact-match scripted edits I rewrote 30 places in the plugin code: I removed milestone and evaluation references (M6–M9, "LONG final2 t3", "RC live run", commit ranges, "before the cascade", "agreed design") and pointers to `docs/`, which do not ship with the plugin. I cut long module docstrings down (advisory, intent, staged, failures.outcome) and trimmed the dash padding from section banners. Then I made 38 similar rewrites in `solution/tests`, replacing each run story with the behaviour it tests. A grep finds no development references left. Unit tests: OK. I did not commit, as they asked.

**Files changed:** solution/norma/{advisory,cues,failures,hooks,intent,items,lifecycle,projector,scope,secrets,service,staged}.py and 18 files in solution/tests/

**Where it stands:** done, not committed. Two pyflakes findings in code (an unused `SEGMENT` import, an f-string without placeholders) are left for the code-cleanup step.
