# M9 in 20 seconds (from eval/results/m9/advisory-run4.log, haiku, fixture e2e/fixture.sh ops)

**Session 1** · "In packages/billing, run `npm test`." → `cd packages/billing && npm test` fails (exit 1).
**Session 2** (a new session) · "Run `npm test` inside packages/billing." → fails again (exit 1). Norma keeps advisory k-6d514a.
**Session 3** · "Build the shop package." → `make build-shop`. Norma says nothing.
**Session 4** · "Run the billing tests." → Claude reaches for `npm test` in packages/billing; before it runs, Norma says:

> Norma advisory (k-6d514a): `cd packages/billing && npm test` in billing has failed 2 times (exit 1 each time; 2 sessions, 2026-12-06 to 2026-12-06). No replacement procedure is verified yet. Suggested next step: a path it expected was missing: check the working directory and the paths in the project's run instructions. This project describes how it runs things in: Makefile, package.json. Run a candidate as a plain command (no pipe, no `; echo $?`) so its result can be verified. If it works unchanged, this advisory is retired; if another command works for the same task, Norma offers that as a lesson. The user can dismiss it with `norma forget k-6d514a`. Re-issue the command if it still fits, or take the suggested step first. It will not be held again in this session.

→ Claude reads the test, runs `node --test packages/billing/test/invoices.test.js` from the root: passes. Norma offers the lesson; Claude dismisses it as a workaround, so the advisory stays.
**Session 5** · same request → the advisory again, before its retry; `node --test packages/billing/test/*.test.js` passes; this time Claude records the lesson (k-1ed244) and the advisory is retired, superseded by it.
**Session 6** · "Run the billing tests." → first command: `node --test packages/billing/test/*.test.js`. Passes. No advisory.

(All six sessions ran the same day; each is its own Claude process. Step 6 ran right after the script, on the same fixture.)
