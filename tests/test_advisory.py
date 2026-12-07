"""An advisory after the same procedure keeps failing with no recovery known."""
import json
import unittest

from norma import hooks
from norma.secrets import SecretGuard
from norma.service import Norma

from test_failures import SECRET, project

AWS = "AKIA" + "Z7QX4MPL2WRT9KDN"


def app(root, sid="s1", read_only=False):
    return Norma(root, guard=SecretGuard(root, environ={}), session_id=sid, read_only=read_only)


def toolu(tid):
    """A tool use id shaped like Claude Code's (token-like to the secret guard)."""
    return None if tid is None else "toolu_01" + (tid + "BdGCsk58pbMSp1UsGuwFD5")[:22]


def fail(a, command, error="Exit code 1\nboom", tid=None):
    return hooks.post_tool_use_failure(a, {"tool_name": "Bash", "tool_input": {"command": command}, "error": error,
                                           "prompt_id": "p1", "tool_use_id": toolu(tid)})


def ok(a, command, stdout="fine", tid="ok1"):
    out = hooks.post_tool_use(a, {"tool_name": "Bash", "tool_input": {"command": command},
                                  "tool_response": {"stdout": stdout}, "prompt_id": "p2", "tool_use_id": tid})
    return ((out or {}).get("hookSpecificOutput") or {}).get("additionalContext") or ""


def before(a, command):
    out = hooks.pre_tool_use(a, {"tool_name": "Bash", "tool_input": {"command": command}, "tool_use_id": "pre"}) or {}
    return (out.get("hookSpecificOutput") or {}).get("permissionDecisionReason") or ""


def items(a):
    return json.loads(a.paths.knowledge.read_text())["items"] if a.paths.knowledge.exists() else []


def advisories(a, status="active"):
    return [i for i in items(a) if i["kind"] == "advisory" and i["status"] == status]


def stored(root):
    out = ""
    for p in list((root / ".norma").rglob("*")) + list((root / ".claude").rglob("*")):
        if p.is_file():
            out += p.read_text(errors="replace")
    return out


CMD = "cd packages/billing && npm test"
WHY = "Exit code 1\nError: Cannot find module '../config/rates'\n    at Module._resolveFilename"


class Advisory(unittest.TestCase):
    def setUp(self):
        self.root = project()
        (self.root / "Makefile").write_text("test-billing:\n\tcd packages/billing && npm test\n")
        self.s1, self.s2 = app(self.root, "s1"), app(self.root, "s2")

    def twice(self):
        fail(self.s1, CMD, WHY, tid="t1")
        fail(self.s2, CMD, WHY, tid="t2")
        return advisories(self.s2)

    def test_two_verified_failures_in_two_sessions_keep_one_advisory(self):
        fail(self.s1, CMD, WHY, tid="t1")
        self.assertEqual(advisories(self.s1), [])
        adv = self.twice()  # t1 again counts once, t2 is the second
        self.assertEqual(len(adv), 1)
        ev = adv[0]["evidence"]
        self.assertEqual((ev["procedure"], ev["area"], ev["failures"], ev["sessions"], ev["exits"]),
                         (CMD, ["billing"], 2, 2, [1, 1]))
        self.assertEqual(ev["causes"], ["import-unresolved", "import-unresolved"])
        fail(self.s2, CMD, WHY, tid="t3")
        self.assertEqual(len(advisories(self.s2)), 1)
        self.assertEqual(advisories(self.s2)[0]["evidence"]["failures"], 3)

    def test_two_spellings_of_one_procedure_in_one_area_count_together(self):
        # Session one ran `npm --prefix packages/billing test`, session two `cd ... && npm test`.
        fail(self.s1, "npm --prefix packages/billing test", WHY, tid="t1")
        fail(self.s2, CMD, WHY, tid="t2")
        adv = advisories(self.s2)
        self.assertEqual([(a["evidence"]["failures"], a["evidence"]["sessions"]) for a in adv], [(2, 2)])
        self.assertIn("Norma advisory", before(app(self.root, "s3"), "npm --prefix packages/billing test"))
        fail(self.s1, "npm --prefix packages/shop test", WHY, tid="t3")  # another area: another procedure
        self.assertEqual(len(advisories(self.s2)), 1)

    def test_two_test_scripts_in_one_package_and_directory_are_two_procedures(self):
        unit, integ = "cd packages/billing && npm run test:unit", "cd packages/billing && npm run test:integration"
        fail(self.s1, unit, WHY, tid="u1")
        fail(self.s2, integ, WHY, tid="i1")
        self.assertEqual(advisories(self.s2), [])  # one failure of each is not two failures of one
        fail(self.s1, integ, WHY, tid="i2")
        adv = advisories(self.s2)
        self.assertEqual([a["evidence"]["procedure"] for a in adv], [integ])
        s3 = app(self.root, "s3")
        self.assertEqual(before(s3, unit), "")  # the unit script is not the advised procedure
        self.assertNotIn("[norma lesson", ok(s3, unit, tid="ok-unit"))  # nor a recovery for it
        self.assertEqual([a["id"] for a in advisories(s3)], [adv[0]["id"]])  # still active
        self.assertIn("Norma advisory", before(s3, integ))
        self.assertEqual(ok(s3, integ, tid="ok-integ"), "")
        self.assertEqual(advisories(s3), [])  # the integration script itself working retires it

    def test_duplicate_hook_events_count_once(self):
        for _ in range(3):
            fail(self.s1, CMD, WHY, tid="t1")
        hooks.post_tool_use(self.s1, {"tool_name": "Bash", "tool_input": {"command": CMD + '; echo "exit=$?"'},
                                      "tool_response": {"stdout": "boom\nexit=1"}, "tool_use_id": toolu("t1")})
        self.assertEqual(advisories(self.s1), [])

    def test_what_does_not_qualify(self):
        cases = [("Permission to use Bash has been denied.", CMD),   # denied: never ran, no exit code
                 ("Exit code 127\nnpm: command not found", CMD),     # machine-specific
                 ("Exit code 1\nnpm ERR! network ETIMEDOUT", CMD),   # transient
                 ("Exit code 137", CMD),                             # killed
                 ("Exit code 1\nerror: Chrome for Testing 131 is not installed in ~/.cache/ms-playwright on this machine",
                  "make e2e-shop"),                                  # machine-specific
                 ("Exit code 1\nboom", CMD + " | tee test.log"),     # the exit status is tee's: not verified
                 ("Exit code 1\nboom", "git push"),                  # not a project procedure
                 ]
        for n, (error, command) in enumerate(cases):
            fail(self.s1, command, error, tid=f"a{n}")
            fail(self.s2, command, error, tid=f"b{n}")
        hooks.post_tool_use_failure(self.s1, {"tool_name": "Bash", "tool_input": {"command": CMD}, "error": "Exit code 1",
                                              "is_interrupt": True, "tool_use_id": "i1"})
        for n in range(2):  # Claude Code says a masked run failed, but not which step or how: ambiguous
            hooks.post_tool_use(self.s1, {"tool_name": "Bash", "tool_input": {"command": CMD + " || true"},
                                          "tool_response": {"stdout": "", "hiddenRunFailure": True}, "tool_use_id": f"h{n}"})
        self.assertEqual(advisories(self.s1), [])

    def test_a_missing_python_module_counts_and_a_dns_failure_does_not(self):
        # Case-insensitively, the DNS code ENOTFOUND sits inside "ModuleNotFoundError"; only the code itself is transient.
        from test_failures import tally, unittest_run
        code, out = unittest_run("    import tally_missing_package  # the import path is wrong\n")
        self.assertEqual(code, 1)
        self.assertIn("ModuleNotFoundError", out)
        run = "python3 -m unittest discover -s tests"
        fail(self.s1, run, f"Exit code 1\n{out}", tid="u1")
        self.assertEqual((sum(len(p["events"]) for p in tally(self.root).values()), advisories(self.s1)), (1, []))
        fail(self.s2, run, f"Exit code 1\n{out}", tid="u2")
        self.assertEqual([a["evidence"]["procedure"] for a in advisories(self.s2)], [run])
        self.assertEqual([c for s in (self.s1, self.s2) for c in s._ledger().get("cues", []) if c["label"] == "lesson"], [])
        dns = "Exit code 1\nError: getaddrinfo ENOTFOUND registry.example.invalid\n    at GetAddrInfoReqWrap.onlookup"
        fail(self.s1, "scripts/sync-rates.sh", dns, tid="d1")
        fail(self.s2, "scripts/sync-rates.sh", dns, tid="d2")
        self.assertEqual([p["cmd"] for p in tally(self.root).values()], [run])  # no tally event for the DNS failure
        self.assertEqual(len(advisories(self.s2)), 1)

    def test_a_masked_run_claude_code_flags_as_failed_counts_with_the_markers_code(self):
        # `cd ... && npm test 2>&1; echo "EXIT CODE: $?"`, which Claude Code flags hiddenRunFailure.
        for n, sess in enumerate((self.s1, self.s2)):
            hooks.post_tool_use(sess, {"tool_name": "Bash", "tool_input": {"command": f'cd {self.root}/packages/billing && npm test 2>&1; echo "EXIT CODE: $?"'},
                                       "tool_response": {"stdout": "Error: ENOENT: no such file or directory\nEXIT CODE: 1",
                                                         "hiddenRunFailure": "tests"}, "tool_use_id": toolu(f"m{n}")})
        adv = advisories(self.s2)
        self.assertEqual([(a["evidence"]["procedure"], a["evidence"]["exits"]) for a in adv], [(CMD, [1, 1])])

    def test_the_same_command_in_another_area_is_another_procedure(self):
        fail(self.s1, CMD, WHY, tid="t1")
        fail(self.s2, "cd packages/shop && npm test", WHY, tid="t2")
        self.assertEqual(advisories(self.s2), [])

    def test_delivered_once_per_session_before_a_retry_and_never_to_unrelated_work(self):
        self.twice()
        fresh = app(self.root, "s3")
        self.assertEqual(before(fresh, "cd packages/shop && npm run build"), "")
        self.assertEqual(before(fresh, "cd packages/shop && npm test"), "")
        self.assertIsNone(hooks.user_prompt_submit(fresh, {"prompt": "Tidy up the shop README"}))
        text = before(fresh, CMD)
        self.assertIn("Norma advisory (k-", text)
        self.assertIn("`cd packages/billing && npm test` in billing has failed 2 times (exit 1 each time; 2 sessions", text)
        self.assertIn("No replacement procedure is verified yet.", text)
        self.assertIn("an import could not be resolved", text)
        self.assertIn("This project describes how it runs things in: Makefile", text)
        self.assertNotIn("Cannot find module", text)  # the cause is a label, never the output
        self.assertEqual(before(fresh, CMD), "")  # not on every call
        self.assertIn("Norma advisory", before(app(self.root, "s4"), CMD))

    def test_the_hold_counts_no_violation_and_an_unchanged_retry_proceeds(self):
        guard = self.s1.record(json.dumps({"kind": "constraint", "speaker": "user", "resolution": {"new": True},
                                           "statement": "Never edit packages/billing/test/fixtures by hand.",
                                           "scope": {"paths": ["packages/billing/**"]},
                                           "guard": {"paths": ["packages/billing/test/fixtures/**"]}}))
        self.assertEqual(guard["result"], "recorded", guard)
        self.twice()
        attempts = self.root / ".norma/local/attempts.json"
        counts_before = attempts.read_text() if attempts.exists() else None
        knowledge_before = self.s1.paths.knowledge.read_text()
        s3 = app(self.root, "s3")
        held = hooks.pre_tool_use(s3, {"tool_name": "Bash", "tool_input": {"command": CMD}, "tool_use_id": toolu("r1")})
        self.assertEqual(held["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("Norma advisory", held["hookSpecificOutput"]["permissionDecisionReason"])
        retry = hooks.pre_tool_use(s3, {"tool_name": "Bash", "tool_input": {"command": CMD}, "tool_use_id": toolu("r2")})
        self.assertIsNone(retry)  # the same command, unchanged, runs
        self.assertEqual(attempts.read_text() if attempts.exists() else None, counts_before)  # no violation counted
        self.assertEqual(self.s1.paths.knowledge.read_text(), knowledge_before)  # no rule changed, nothing escalated

    def test_under_a_write_hold_the_advisory_is_told_without_holding_the_command(self):
        self.twice()
        held_turn = app(self.root, "s3", read_only=True)  # it cannot note that it told: holding would repeat forever
        for n in range(2):
            out = hooks.pre_tool_use(held_turn, {"tool_name": "Bash", "tool_input": {"command": CMD}, "tool_use_id": toolu(f"w{n}")})
            spec = (out or {}).get("hookSpecificOutput") or {}
            self.assertNotEqual(spec.get("permissionDecision"), "deny")
            self.assertIn("Norma advisory", spec.get("additionalContext", ""))

    def test_a_retry_chained_with_other_commands_is_still_told_before_it_runs(self):
        # A retry chained with other commands: `cd packages/billing && npm test 2>&1; echo "exit=$?"; cd <root> && node --test ...; echo ...`
        self.twice()
        chained = (f'cd {self.root}/packages/billing && npm test 2>&1; echo "exit=$?"; '
                   f'cd {self.root} && node --test packages/billing/test/invoices.test.js 2>&1; echo "exit=$?"')
        self.assertIn("Norma advisory", before(app(self.root, "s3"), chained))
        self.assertEqual(before(app(self.root, "s4"), f'cd {self.root} && node --test packages/billing/test/x.test.js'), "")

    def test_the_user_can_dismiss_it_and_it_stays_dismissed(self):
        adv = self.twice()[0]
        self.assertEqual(self.s2.forget(adv["id"])["result"], "retired")
        self.assertEqual(before(app(self.root, "s3"), CMD), "")
        fail(self.s1, CMD, WHY, tid="t3")
        fail(self.s2, CMD, WHY, tid="t4")
        self.assertEqual(advisories(self.s2), [])

    def test_held_turns_write_nothing(self):
        for n in range(3):
            fail(app(self.root, f"h{n}", read_only=True), CMD, WHY, tid=f"h{n}")
        self.assertFalse((self.root / ".norma/local/failure-tally.json").exists())
        self.assertFalse(self.s1.paths.knowledge.exists())

    def test_secrets_in_failing_output_or_the_command_are_never_kept(self):
        leak = f"Exit code 1\nAuthError: key {SECRET} rejected; AWS_ACCESS_KEY_ID={AWS}\n"
        fail(self.s1, CMD, leak, tid="t1")
        fail(self.s2, CMD, leak, tid="t2")
        self.assertEqual(len(advisories(self.s2)), 1)
        with_secret = f"BILLING_SANDBOX_KEY={SECRET} make test-billing"
        fail(self.s1, with_secret, "Exit code 2", tid="t3")
        fail(self.s2, with_secret, "Exit code 2", tid="t4")
        self.assertEqual(len(advisories(self.s2)), 1)  # the command held a secret: journaled without it, never advised
        everything = stored(self.root)
        self.assertNotIn(SECRET, everything)
        self.assertNotIn(AWS, everything)
        self.assertNotIn("AuthError", everything)

    def test_it_cannot_become_a_guard_a_rule_or_a_staged_check(self):
        k = self.twice()[0]["id"]
        for result in (self.s2.enforce(k), self.s2.confirm(k), self.s2.enable_check(k)):
            self.assertEqual(result["result"], "rejected", result)
        rule_files = "".join(p.read_text() for p in (self.root / ".claude").rglob("*.md"))
        self.assertNotIn(k, rule_files)  # never loaded as a rule
        self.assertNotIn("[checked on commits]", self.s2.status())
        self.assertIsNone(advisories(self.s2)[0]["guard"])

    def test_the_same_procedure_succeeding_retires_it(self):
        k = self.twice()[0]["id"]
        self.assertEqual(ok(app(self.root, "s3"), CMD), "")
        self.assertEqual(advisories(self.s2), [])
        retired = advisories(self.s2, "retired")[0]
        self.assertEqual(retired["id"], k)
        self.assertIn("the procedure worked on", retired["status_reason"])
        self.assertEqual(before(app(self.root, "s4"), CMD), "")

    def test_an_unrelated_success_leaves_it_alone(self):
        self.twice()
        s3 = app(self.root, "s3")
        for command in ("cd packages/shop && npm test", "make build-billing", "git status"):
            self.assertEqual(ok(s3, command), "")
        self.assertEqual(len(advisories(s3)), 1)

    def test_a_verified_recovery_replaces_it_with_the_lesson(self):
        k = self.twice()[0]["id"]
        s3 = app(self.root, "s3")
        text = ok(s3, "make test-billing")
        self.assertIn("[norma lesson c1]", text)
        self.assertIn(f"replaces advisory {k}", text)
        self.assertIn('"cue": "c1"', text)  # the cue id itself, not a placeholder
        self.assertIn("In earlier sessions", text)
        out = s3.record(json.dumps({"kind": "procedure", "speaker": "observed", "cue": "c1",
                                    "statement": "Run billing tests from the repo root with make test-billing",
                                    "rationale": "Inside packages/billing the tests cannot find ../config/rates.",
                                    "scope": {"paths": ["packages/billing/**"], "tasks": {"triggers": ["billing tests"]}}}))
        self.assertEqual(out["result"], "recorded", out)
        by = {i["id"]: i for i in items(s3)}
        self.assertEqual((by[k]["status"], by[k]["superseded_by"]), ("retired", out["item"]))
        lesson = by[out["item"]]
        self.assertEqual((lesson["kind"], lesson["evidence"]["failed"], lesson["evidence"]["worked"]),
                         ("procedure", CMD, "make test-billing"))
        self.assertEqual(before(app(self.root, "s4"), CMD), "")  # no advisory any more



class PlainTestRun(unittest.TestCase):
    """A plain unittest run of the advised procedure retires the advisory only when its tests ran and passed."""
    CMD = "python3 -m unittest discover -s tests"

    def test_zero_or_skipped_tests_leave_the_advisory_and_passing_tests_retire_it(self):
        from test_failures import PlainTestRunnerVerdict as Runs
        Runs.setUpClass()
        root = project()
        for n, sid in enumerate(("s1", "s2")):
            fail(app(root, sid), self.CMD, "Exit code 1\nAssertionError: 1 != 2\nFAILED (failures=1)", tid=f"f{n}")
        adv = advisories(app(root))
        self.assertEqual(len(adv), 1)
        for n, case in enumerate(("zero", "skipped")):
            with self.subTest(case=case):
                s3 = app(root, f"z{n}")
                self.assertIn("Norma advisory", before(s3, self.CMD))
                hooks.post_tool_use(s3, {"tool_name": "Bash", "tool_input": {"command": self.CMD}, "prompt_id": "p",
                                         "tool_response": {"stdout": "", "stderr": Runs.runs[case]}, "tool_use_id": f"z{n}"})
                self.assertEqual([a["id"] for a in advisories(s3)], [adv[0]["id"]])
        s4 = app(root, "s4")
        hooks.post_tool_use(s4, {"tool_name": "Bash", "tool_input": {"command": self.CMD}, "prompt_id": "p",
                                 "tool_response": {"stdout": "", "stderr": Runs.runs["passed"]}, "tool_use_id": "ok"})
        self.assertEqual(advisories(s4), [])  # the positive control
        self.assertEqual([a["id"] for a in advisories(s4, "retired")], [adv[0]["id"]])

    def test_with_a_leading_assignment_only_passing_tests_retire_it(self):
        from test_failures import PlainTestRunnerVerdict as Runs
        Runs.setUpClass()
        root, cmd = project(), "PYTHONPATH=src " + self.CMD
        for n, sid in enumerate(("s1", "s2")):
            fail(app(root, sid), cmd, "Exit code 1\nAssertionError: 1 != 2\nFAILED (failures=1)", tid=f"f{n}")
        adv = advisories(app(root))
        self.assertEqual([a["evidence"]["procedure"] for a in adv], [cmd])
        for n, case in enumerate(("zero", "skipped")):
            with self.subTest(case=case):
                s3 = app(root, f"z{n}")
                hooks.post_tool_use(s3, {"tool_name": "Bash", "tool_input": {"command": cmd}, "prompt_id": "p",
                                         "tool_response": {"stdout": "", "stderr": Runs.runs[case]}, "tool_use_id": f"z{n}"})
                self.assertEqual([a["id"] for a in advisories(s3)], [adv[0]["id"]])
                self.assertEqual([c for c in s3._ledger().get("cues", []) if c["label"] == "lesson"], [])
        s4 = app(root, "s4")
        hooks.post_tool_use(s4, {"tool_name": "Bash", "tool_input": {"command": cmd}, "prompt_id": "p",
                                 "tool_response": {"stdout": "", "stderr": Runs.runs["passed"]}, "tool_use_id": "ok"})
        self.assertEqual([a["id"] for a in advisories(s4, "retired")], [adv[0]["id"]])  # the positive control

if __name__ == "__main__":
    unittest.main()
