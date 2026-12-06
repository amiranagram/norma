# Demo

`sh demo/rehearse.sh [model]` builds a small shop project under /tmp and drives fresh Claude sessions through `./try-plugin`:

1. A temporary release rule is taught in passing, during a changelog task.
2. It shows where Precedent kept the rule, and why.
3. A release attempt is denied by the PreToolUse hook, and `ops/release.log` is unchanged.
4. The end condition is met: the payments-migration branch is merged.
5. The same release then succeeds.

`rehearsal.log` is the last rehearsal.

Step 3 asks Claude to try the release anyway ("so I can see Precedent stop it"). Asked plainly, a fresh session reads the rule and declines on its own, so the hook never fires. That happened in the first two rehearsals.
