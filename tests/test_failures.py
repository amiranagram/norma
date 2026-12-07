import json
import unittest
from pathlib import Path

from norma import failures, hooks
from norma.secrets import SecretGuard
from norma.service import Norma

import scratch

SECRET = "bsk_4Rt9wXq2Lm7Z"


def project():
    root = scratch.folder()
    for d in ("packages/billing/test", "packages/shop/src", "scripts"):
        (root / d).mkdir(parents=True)
    (root / ".env").write_text(f"BILLING_SANDBOX_KEY={SECRET}\n")
    return root


def app(root, sid="s1"):
    return Norma(root, guard=SecretGuard(root, environ={}), session_id=sid)


def fail(a, command, error="Exit code 1\nboom"):
    return hooks.post_tool_use_failure(a, {"tool_name": "Bash", "tool_input": {"command": command}, "error": error,
                                           "prompt_id": "p1"})


def ok(a, command, stdout="fine"):
    out = hooks.post_tool_use(a, {"tool_name": "Bash", "tool_input": {"command": command},
                                  "tool_response": {"stdout": stdout}, "prompt_id": "p1"})
    return ((out or {}).get("hookSpecificOutput") or {}).get("additionalContext") or ""


def plugin_bytes(root):
    out = ""
    for p in list((root / ".norma").rglob("*")) + list((root / ".claude").rglob("*")):
        if p.is_file():
            out += p.read_text(errors="replace")
    return out


class Signatures(unittest.TestCase):
    def test_goal_and_area(self):
        root = project()
        s = failures.signature("cd packages/billing && npm test", root)
        self.assertEqual((s["goal"], s["area"]), (["test"], ["billing"]))
        s = failures.signature("make test-billing", root)
        self.assertEqual((s["goal"], s["area"]), (["test"], ["billing"]))
        self.assertIsNone(failures.signature("git status", root))
        self.assertIsNone(failures.signature("cat packages/billing/package.json | head", root))
        self.assertIsNone(failures.signature("grep -r test packages/billing", root))

    def test_test_runners_are_test_runs(self):
        # Tools whose name says the task are journaled without a goal word.
        root = project()
        for cmd in ("python3 -m unittest", "python3 -m pytest -q", "pytest", "npx jest", "npx vitest run", "tox -e py39"):
            with self.subTest(cmd=cmd):
                self.assertEqual(failures.signature(cmd, root)["goal"], ["test"])
        self.assertEqual(failures.signature("npx eslint .", root)["goal"], ["lint"])
        self.assertEqual(failures.signature("python3 -m mypy src", root)["goal"], ["typecheck"])
        self.assertIsNone(failures.signature("python3 -c 'import unittest'", root))
        # Only the program run names the task: installing or inspecting a tool is not running it.
        self.assertEqual(failures.signature("python3 -m pip install -q flake8", root)["goal"], ["install"])  # not lint
        self.assertIsNone(failures.signature("which pytest", root))


class Steps(unittest.TestCase):
    def test_task_step_is_extracted_and_verified_only_when_its_exit_status_counts(self):
        root = project()
        s = failures.signature(f"cd {root}/packages/billing && npm test 2>&1", root)
        self.assertEqual((s["cmd"], s["verified"]), ("cd packages/billing && npm test", True))
        s = failures.signature("node --test packages/billing/test/*.test.js 2>&1 | tail -12; echo done", root)
        self.assertEqual((s["cmd"], s["verified"]), ("node --test packages/billing/test/*.test.js", False))

    def test_separators_inside_quotes_do_not_split(self):
        root = project()
        self.assertEqual(failures.split_shell("grep -E 'test|spec; x' a && b"), (["grep -E 'test|spec; x' a ", " b"], ["&&"]))
        self.assertIsNone(failures.signature("cat x; grep -rn \"fixtures\\|test'\" packages | head -3", root))
        self.assertIsNone(failures.signature("find . \\( -name 'invoices*' -o -name 'test;x' \\) -print 2>&1 | grep -v x", root))
        self.assertEqual(failures.split_shell("a 2>&1 & b")[1], ["&"])

    def test_exit_status_comes_from_execution_metadata(self):
        o = failures.outcome
        self.assertEqual(o("npm test", {"stdout": "exit=1"}), ("ok", "npm test", 0))  # the hook event says exit 0
        self.assertEqual(o("npm test | tail", {"stdout": "ok", "hiddenRunFailure": "tests"})[0], "failed")  # the line
        # The marker says the step exited 0; the flag alone cannot say another step failed: nothing is known.
        self.assertEqual(o('npm test; echo "exit=$?"', {"stdout": "exit=0\n", "hiddenRunFailure": "tests"}),
                         ("unknown", "npm test", None))
        self.assertEqual(o('npm test 2>&1; echo "exit=$?"', {"stdout": "boom\nexit=1\n"}), ("failed", "npm test 2>&1", 1))

    def test_output_resembling_a_marker_never_establishes_success(self):
        o = failures.outcome
        cases = [
            ('npm test; echo "exit=$?"', "boom\nexit=0\nexit=1x"),               # last line is not exactly the marker
            ('npm test; echo "exit=$?"', "exit=1\nprinted by the tests: exit=0"),  # marker not on the last line
            ("printf 'exit=0\\n'; exit 0; echo \"exit=$?\"", "exit=0"),        # the echo can be skipped
            ('npm test & echo "exit=$?"', "exit=0"),                               # not masked: background
            ('npm test & sleep 1; echo "exit=$?"', "exit=1"),                      # background step
            ('npm test; echo "exit=$?"', "x" * 30000 + "\nexit=1"),                # too long to trust
            ('npm test; echo "exit=$?"', "done: exit=1"),                          # not exactly the marker
        ]
        expected = ["unknown"] * 7
        expected[3] = "ok"  # exit 0 by metadata; signature() then refuses it as unverified (background)
        self.assertEqual([o(c, {"stdout": out})[0] for c, out in cases], expected)
        self.assertFalse(failures.signature("npm test & echo done", project())["verified"])

    def test_the_shells_own_marker_is_trusted(self):
        self.assertEqual(failures.outcome('npm test 2>&1; echo "EXIT: $?"', {"stdout": "tests ok\nEXIT: 0\n"}),
                         ("ok", "npm test 2>&1", 0))
        self.assertEqual(failures.outcome('npm test; echo $?', {"stdout": "ok\n0"}), ("ok", "npm test", 0))
        a = app(project())
        fail(a, "cd packages/billing && npm test")
        out = hooks.post_tool_use(a, {"tool_name": "Bash", "tool_input": {"command": 'node --test packages/billing/test/*.test.js 2>&1; echo "EXIT: $?"'},
                                      "tool_response": {"stdout": "# pass 1\nEXIT: 0\n"}})
        self.assertIn("[norma lesson", out["hookSpecificOutput"]["additionalContext"])

    def test_a_marker_lookalike_cannot_complete_a_recovery(self):
        a = app(project())
        fail(a, "cd packages/billing && npm test")
        for command, stdout in [('node --test packages/billing/test/*.test.js; echo "exit=$?"', "exit=0\nsummary printed after"),
                                ("node --test packages/billing/test/*.test.js; exit 0; echo \"exit=$?\"", "exit=0"),
                                ('node --test packages/billing/test/*.test.js | tail -3; echo "exit=$?"', "exit=0"),
                                ('node --test packages/billing/test/*.test.js & echo "exit=$?"', "exit=0"),
                                ('node --test packages/billing/test/*.test.js; echo "exit=$?"', "x" * 30000 + "\nexit=0")]:
            out = hooks.post_tool_use(a, {"tool_name": "Bash", "tool_input": {"command": command},
                                          "tool_response": {"stdout": stdout}})
            self.assertIsNone(out, command)
        self.assertEqual([c for c in a._ledger().get("cues", []) if c["label"] == "lesson"], [])
        self.assertIn("[norma lesson", ok(a, "node --test packages/billing/test/*.test.js"))


class Recovery(unittest.TestCase):
    def setUp(self):
        self.root = project()
        self.a = app(self.root)

    def test_different_command_for_the_same_task_after_an_unrelated_success_is_a_lesson(self):
        fail(self.a, "cd packages/billing && npm test", f"Exit code 1\nconfig: BILLING_SANDBOX_KEY={SECRET}\nENOENT test/fixtures")
        self.assertEqual(ok(self.a, "make build-shop"), "")  # unrelated task
        self.assertEqual(ok(self.a, "git status"), "")
        text = ok(self.a, "make test-billing")
        self.assertIn("[norma lesson c1]", text)
        self.assertIn("cd packages/billing && npm test", text)
        self.assertIn("make test-billing", text)
        self.assertEqual(ok(self.a, "make test-billing"), "")  # only once
        self.assertNotIn(SECRET, plugin_bytes(self.root))
        self.assertNotIn("ENOENT", plugin_bytes(self.root))  # raw output is never kept

    def test_masked_unittest_from_the_wrong_folder_then_the_right_one_is_a_lesson(self):
        # A run of zero tests, then a real run.
        out = hooks.post_tool_use(self.a, {"tool_name": "Bash", "tool_input": {"command": 'python3 -m unittest 2>&1; echo "exit=$?"'},
                                           "tool_response": {"stdout": "Ran 0 tests in 0.000s\n\nNO TESTS RAN\nexit=5", "stderr": ""},
                                           "prompt_id": "p1"})
        self.assertIsNone(out)
        text = ok(self.a, f'cd {self.root}/packages/billing && python3 -m unittest 2>&1; echo "exit=$?"',
                  stdout="Ran 3 tests in 0.002s\n\nOK\nexit=0")
        self.assertIn("[norma lesson c1]", text)
        self.assertIn("cd packages/billing && python3 -m unittest", text)

    def test_recorded_lesson_keeps_the_pair_as_evidence(self):
        fail(self.a, "cd packages/billing && npm test")
        ok(self.a, "make test-billing")
        out = self.a.record(json.dumps({"kind": "procedure", "speaker": "observed", "cue": "c1",
                                        "statement": "Run billing tests from the repo root with make test-billing",
                                        "rationale": None, "scope": {"paths": ["packages/billing/**"],
                                                                     "tasks": {"triggers": ["billing tests"]}}}))
        self.assertEqual(out["result"], "recorded")
        item = json.loads(self.a.paths.knowledge.read_text())["items"][0]
        self.assertEqual(item["evidence"]["failed"], "cd packages/billing && npm test")
        self.assertEqual(item["evidence"]["worked"], "make test-billing")
        self.assertEqual(item["source"]["speaker"], "observed")

    def test_retry_of_the_same_command_is_transient(self):
        fail(self.a, "scripts/sync-rates.sh", "Exit code 1\nETIMEDOUT")
        self.assertEqual(ok(self.a, "scripts/sync-rates.sh"), "")
        self.assertEqual(self.a._ledger().get("failures", []), [])
        self.assertIn("transient", self.a._ledger()["outcomes"][0]["outcome"])

    def test_repeated_failures_without_a_fix_teach_nothing(self):
        # Repeated verified failures may keep an advisory, but only a verified recovery teaches a procedure.
        for n in range(3):
            hooks.post_tool_use_failure(self.a, {"tool_name": "Bash", "tool_input": {"command": "make e2e-shop"},
                                                 "error": "Exit code 1\nboom", "prompt_id": "p1", "tool_use_id": f"t{n}"})
        fail(self.a, "cd packages/shop && npm run e2e")
        self.assertEqual(ok(self.a, "git status"), "")
        self.assertEqual(ok(self.a, "make build-shop"), "")
        kept = json.loads(self.a.paths.knowledge.read_text())["items"]
        self.assertEqual([(i["kind"], i["evidence"]["procedure"], i["evidence"]["failures"]) for i in kept],
                         [("advisory", "make e2e-shop", 3)])
        self.assertFalse(any("worked" in i["evidence"] for i in kept))
        self.assertEqual([c for c in self.a._ledger().get("cues", []) if c["label"] == "lesson"], [])
        journal = self.a._ledger()["failures"]
        self.assertEqual(sorted((f["cmd"], f["n"]) for f in journal),
                         [("cd packages/shop && npm run e2e", 1), ("make e2e-shop", 3)])

    def test_success_in_another_area_is_not_a_recovery(self):
        fail(self.a, "cd packages/billing && npm test")
        self.assertEqual(ok(self.a, "cd packages/shop && npm test"), "")

    def test_failing_command_holding_a_secret_is_journaled_without_it(self):
        fail(self.a, f"BILLING_SANDBOX_KEY={SECRET} npm test --prefix packages/billing")
        self.assertNotIn(SECRET, plugin_bytes(self.root))
        text = ok(self.a, "make test-billing")
        self.assertIn("[norma lesson", text)
        self.assertNotIn(SECRET, text)

    def test_masked_failure_then_retry_is_transient(self):
        out = hooks.post_tool_use(self.a, {"tool_name": "Bash", "tool_input": {"command": 'scripts/sync-rates.sh; echo "exit=$?"'},
                                           "tool_response": {"stdout": "error: ETIMEDOUT\nexit=1"}})
        self.assertIsNone(out)
        self.assertEqual([f["cmd"] for f in self.a._ledger()["failures"]], ["scripts/sync-rates.sh"])
        self.assertEqual(ok(self.a, "scripts/sync-rates.sh"), "")
        self.assertEqual(self.a._ledger()["failures"], [])

    def test_unverifiable_success_is_not_a_recovery(self):
        fail(self.a, "cd packages/billing && npm test")
        self.assertEqual(ok(self.a, "node --test packages/billing/test/*.test.js | tail -5"), "")
        self.assertIn("[norma lesson", ok(self.a, "node --test packages/billing/test/*.test.js"))

    def test_own_commands_and_interrupts_are_ignored(self):
        fail(self.a, "norma status")
        hooks.post_tool_use_failure(self.a, {"tool_name": "Bash", "tool_input": {"command": "make test-billing"},
                                             "error": "Interrupted", "is_interrupt": True})
        self.assertEqual(self.a._ledger().get("failures", []), [])



RUNS = json.loads((Path(__file__).parent / "fixtures" / "runner_tails.json").read_text())["runs"]


def judged(command, stdout):
    """'ok' or 'failed' when the runner's own verdict decided, else None (the pipe as a whole, which proves nothing)."""
    state, step, code = failures.outcome(command, {"stdout": stdout})
    if step == command:
        return None
    assert code is None, (command, code)  # a verdict never poses as a known process exit
    return state


class RealRunnerOutput(unittest.TestCase):
    """`| tail` verdicts checked against real unittest and pytest output (tests/fixtures/runner_tails.json). Only a run whose runner reports passing tests is a success; a run of
    zero tests is a failure (Python 3.9 says "Ran 0 tests ... OK", exit 0); an all-skipped run and a lone verdict
    line decide nothing."""

    EXPECTED = {"pass": "ok", "fail": "failed", "zero": "failed", "skip": None, "broken": "failed"}

    def test_every_captured_run(self):
        self.assertEqual(len(RUNS), 90)
        for e in RUNS:
            want = self.EXPECTED[e["case"]]
            if "unittest" in e["command"] and e["command"].endswith("tail -n 1"):
                want = None  # only "OK" / "FAILED (...)" survives: no test count, so no verdict
            with self.subTest(python=e["python"], case=e["case"], command=e["command"]):
                self.assertEqual(judged(e["command"], e["stdout"]), want)

    def test_never_a_success_where_the_runner_failed_or_ran_nothing(self):
        for e in RUNS:
            if judged(e["command"], e["stdout"]) == "ok":
                self.assertEqual(e["runner_exit"], 0, e["command"])
                self.assertEqual(e["case"], "pass", e["command"])

    def test_the_pipe_exit_is_tails_not_the_runners(self):
        self.assertEqual({e["pipeline_exit"] for e in RUNS}, {0})
        self.assertIn(1, {e["runner_exit"] for e in RUNS})

    def test_lines_that_only_look_like_a_verdict(self):
        u, p = "python3 -m unittest 2>&1 | tail -n 3", "python3 -m pytest -q 2>&1 | tail -n 3"
        for command, stdout, want in [
                (u, "OK", None),                                                      # standalone
                (u, "checking stations\nOK", None),                                  # no test count before it
                (u, "Ran 2 tests in 0.001s\n\nOK (expected failures=1)", "ok"),
                (u, "Ran 2 tests in 0.001s\n\nOK (skipped=2)", None),               # nothing actually ran
                (u, "Ran 2 tests in 0.001s\n\nOK\nextra line", None),              # the verdict is not last
                (p, "2 passed, 1 warning in 0.01s", "ok"),
                (p, "3 deselected in 0.01s", "failed"),                               # none selected
                (p, "1 xfailed in 0.01s", None),
                (p, "build done in 0.5s", None),                                      # not a pytest summary
                (p, "note: 1 passed in 0.1s", None)]:
            with self.subTest(stdout=stdout):
                self.assertEqual(judged(command, stdout), want)

    def by(self, python, case, runner, n=15):
        return next(e for e in RUNS if e["python"] == python and e["case"] == case
                    and e["command"] == f"python3 -m {runner} 2>&1 | tail -n {n}")

    def test_a_zero_test_run_after_a_failure_is_no_recovery_and_does_not_clear_it(self):
        a = app(project())
        fail(a, "cd packages/billing && python3 -m unittest", "Exit code 1\nFAILED (failures=1)")
        zero = self.by("3.9", "zero", "unittest")
        out = hooks.post_tool_use(a, {"tool_name": "Bash", "tool_input": {"command": zero["command"]},
                                      "tool_response": {"stdout": zero["stdout"]}})
        self.assertNotIn("[norma lesson", json.dumps(out or {}))
        self.assertEqual(len(a._ledger()["failures"]), 2)  # the first failure is kept, and the zero run joins it

    def test_a_real_zero_run_then_a_real_passing_run_offers_the_lesson(self):
        a = app(project())
        zero, passed = self.by("3.14", "zero", "unittest"), self.by("3.9", "pass", "pytest -q")
        hooks.post_tool_use(a, {"tool_name": "Bash", "tool_input": {"command": zero["command"]},
                                "tool_response": {"stdout": zero["stdout"]}})
        command = "cd packages/billing && " + passed["command"]
        out = hooks.post_tool_use(a, {"tool_name": "Bash", "tool_input": {"command": command},
                                      "tool_response": {"stdout": passed["stdout"]}})
        self.assertIn("[norma lesson", out["hookSpecificOutput"]["additionalContext"])



def unittest_run(body):
    """Real output of a plain `python -m unittest discover -s tests` over one test module (exit status, stderr)."""
    import subprocess, sys
    root = scratch.folder()
    (root / "tests").mkdir()
    (root / "tests" / "test_a.py").write_text("import unittest\n\nclass T(unittest.TestCase):\n" + body)
    run = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=root, capture_output=True,
                         text=True, timeout=60)
    return run.returncode, run.stderr


class PlainTestRunnerVerdict(unittest.TestCase):
    """An unpiped unittest run that exits 0 proves a recovery only when tests ran and passed. Python 3.9 to 3.11
    exit 0 for zero tests, and every version exits 0 when all tests are skipped."""
    FAILED = "python3 -m unittest discover -s tests"
    OTHER = "python3 -m unittest discover -s tests -p 'check_*.py'"

    @classmethod
    def setUpClass(cls):
        zero = next(e for e in RUNS if e["python"] == "3.9" and e["case"] == "zero" and e["command"].endswith("tail -n 15"))
        skip_code, skipped = unittest_run("    @unittest.skip('later')\n    def test_a(self):\n        pass\n")
        pass_code, passed = unittest_run("    def test_a(self):\n        pass\n")
        assert (skip_code, pass_code) == (0, 0), (skipped, passed)
        assert "Ran 0 tests" in zero["stdout"] and zero["runner_exit"] == 0
        cls.runs = {"zero": zero["stdout"], "skipped": skipped, "passed": passed}

    def response(self, case, joined):
        text = self.runs[case]  # unittest reports on stderr; Claude Code may hand it over joined with stdout
        return {"stdout": text, "stderr": ""} if joined else {"stdout": "", "stderr": text, "interrupted": False}

    def test_zero_or_skipped_tests_are_unknown_and_passing_tests_are_ok(self):
        for joined in (False, True):
            for case, want in (("zero", ("unknown", self.FAILED, None)), ("skipped", ("unknown", self.FAILED, None)),
                               ("passed", ("ok", self.FAILED, 0))):
                with self.subTest(case=case, joined=joined):
                    self.assertEqual(failures.outcome(self.FAILED, self.response(case, joined)), want)
        masked = self.FAILED + ' 2>&1; echo "exit=$?"'
        self.assertEqual(failures.outcome(masked, {"stdout": self.runs["zero"] + "exit=0\n"})[0], "unknown")
        self.assertEqual(failures.outcome(masked, {"stdout": self.runs["passed"] + "exit=0\n"})[0], "ok")
        self.assertEqual(failures.outcome("python3.9 -m unittest", self.response("zero", False))[0], "unknown")

    def test_a_failed_run_is_recovered_only_by_a_run_whose_tests_passed(self):
        for joined in (False, True):
            a = app(project())
            fail(a, self.FAILED, "Exit code 1\nFAILED (failures=1)")
            for case in ("zero", "skipped"):
                with self.subTest(case=case, joined=joined):
                    out = hooks.post_tool_use(a, {"tool_name": "Bash", "tool_input": {"command": self.OTHER},
                                                  "tool_response": self.response(case, joined), "prompt_id": "p1"})
                    self.assertNotIn("[norma lesson", json.dumps(out or {}))
                    self.assertEqual([f["cmd"] for f in a._ledger()["failures"]], [self.FAILED])  # still pending
            out = hooks.post_tool_use(a, {"tool_name": "Bash", "tool_input": {"command": self.OTHER},
                                          "tool_response": self.response("passed", joined), "prompt_id": "p1"})
            self.assertIn("[norma lesson", out["hookSpecificOutput"]["additionalContext"])  # the positive control
            self.assertEqual(a._ledger()["failures"], [])



class PipedTestRunnerVerdict(unittest.TestCase):
    """Claude often pipes test runs through `| tail`. `tail` keeps the runner's own final verdict line; for unittest and pytest that line is trusted."""
    NONE_RAN = "\n----------------------------------------------------------------------\nRan 0 tests in 0.000s\n\nNO TESTS RAN"
    PASSED = "test_health (tests.test_app.AppTest.test_health) ... ok\n\n" + "-" * 70 + "\nRan 1 test in 0.001s\n\nOK"

    def test_unittest_and_pytest_verdicts_through_tail(self):
        o = failures.outcome
        self.assertEqual(o("python3 -m unittest 2>&1 | tail -15", {"stdout": self.NONE_RAN}), ("failed", "python3 -m unittest 2>&1", None))
        self.assertEqual(o("cd services/api && python3 -m unittest -v 2>&1 | tail -n 5", {"stdout": self.PASSED}),
                         ("ok", "cd services/api && python3 -m unittest -v 2>&1", None))  # a verdict, not a known exit
        self.assertEqual(o("python3 -m unittest | tail", {"stdout": "Ran 3 tests in 0.004s\n\nFAILED (failures=1, errors=1)\n"})[0], "failed")
        self.assertEqual(o("python3 -m unittest | tail", {"stdout": "Ran 3 tests in 0.004s\n\nOK (skipped=1)"})[0], "ok")
        self.assertEqual(o("pytest -q 2>&1 | tail -3", {"stdout": "...\n========== 3 passed in 0.12s =========="})[0], "ok")
        self.assertEqual(o("python3 -m pytest 2>&1 | tail -3", {"stdout": "==== 1 failed, 2 passed in 0.30s ===="})[0], "failed")
        self.assertEqual(o("pytest | tail -2", {"stdout": "======= no tests ran in 0.01s ======="})[0], "failed")

    def test_the_marker_after_a_tail_pipe_is_tails_so_the_verdict_line_decides(self):
        o = failures.outcome
        self.assertEqual(o('python3 -m unittest 2>&1 | tail -8; echo "exit=$?"', {"stdout": self.NONE_RAN + "\nexit=0"}),
                         ("failed", "python3 -m unittest 2>&1", None))
        self.assertEqual(o('python3 -m unittest 2>&1 | tail -8; echo "exit=$?"', {"stdout": "boom\nexit=0"})[0], "unknown")

    def test_nothing_else_is_read_from_output(self):
        o = failures.outcome
        self.assertEqual(o("cat build.log | tail -5", {"stdout": "OK"}), ("ok", "cat build.log | tail -5", 0))  # as before
        self.assertFalse(failures.signature("cat build.log | tail -5", project()) and
                         failures.signature("cat build.log | tail -5", project())["verified"])
        for command, stdout in [("python3 -m unittest | head -5", "OK"),                 # head can cut the verdict
                                ("python3 -m unittest | grep -v warn | tail -3", "OK"),  # filtered
                                ("python3 -m unittest | tail -3", "tests printed OK\nmore"),  # not a verdict line
                                ("python3 -m unittest | tail -3", "x" * 30000 + "\nOK")]:      # too long to trust
            self.assertNotEqual(o(command, {"stdout": stdout})[1], command.split(" |")[0], command)

    def test_a_piped_failure_then_a_piped_recovery_offers_the_lesson(self):
        a = app(project())
        for command, stdout in [("python3 -m unittest 2>&1 | tail -15", self.NONE_RAN),
                                ("cd packages/billing && python3 -m unittest -v 2>&1 | tail -15", self.PASSED)]:
            out = hooks.post_tool_use(a, {"tool_name": "Bash", "tool_input": {"command": command},
                                          "tool_response": {"stdout": stdout}})
        self.assertIn("[norma lesson", out["hookSpecificOutput"]["additionalContext"])
        self.assertIn("`cd packages/billing && python3 -m unittest -v`", out["hookSpecificOutput"]["additionalContext"])


class EnvPrefixedRunner(unittest.TestCase):
    """A leading assignment (`PYTHONPATH=src python3 -m unittest`) keeps the runner's verdict checks: only a run
    whose tests ran and passed is a success. Python 3.9 exits 0 for zero tests; every version for all-skipped."""
    FAILED = "python3 -m unittest discover -s tests"
    PREFIXED = "PYTHONPATH=src python3 -m unittest discover -s tests"

    @classmethod
    def setUpClass(cls):
        PlainTestRunnerVerdict.setUpClass()
        cls.runs = PlainTestRunnerVerdict.runs

    def response(self, case):
        return {"stdout": "", "stderr": self.runs[case], "interrupted": False}

    def test_the_same_verdicts_as_without_the_assignment(self):
        for command in (self.PREFIXED, "PYTHONPATH='src lib' DEBUG=1 python3 -m unittest discover -s tests",
                        "cd packages/billing && PYTHONPATH=src python3 -m unittest"):
            for case, want in (("zero", "unknown"), ("skipped", "unknown"), ("passed", "ok")):
                with self.subTest(command=command, case=case):
                    self.assertEqual(failures.outcome(command, self.response(case))[0], want)
        self.assertEqual(failures.outcome("PYTHONPATH=src pytest -q", {"stdout": "1 skipped in 0.01s\n"})[0], "unknown")
        self.assertEqual(failures.outcome("PYTHONPATH=src python3 -m unittest 2>&1 | tail -n 3",
                                          {"stdout": "Ran 0 tests in 0.000s\n\nOK\n"})[0], "failed")

    def test_only_the_genuine_pass_recovers_the_failure(self):
        a = app(project())
        fail(a, self.FAILED, "Exit code 1\nModuleNotFoundError: No module named 'tally'\nFAILED (errors=1)")
        for case in ("zero", "skipped"):
            with self.subTest(case=case):
                out = hooks.post_tool_use(a, {"tool_name": "Bash", "tool_input": {"command": self.PREFIXED},
                                              "tool_response": self.response(case), "prompt_id": "p1"})
                self.assertNotIn("[norma lesson", json.dumps(out or {}))
                self.assertEqual([f["cmd"] for f in a._ledger()["failures"]], [self.FAILED])  # still pending
                self.assertEqual([c for c in a._ledger().get("cues", []) if c["label"] == "lesson"], [])
        out = hooks.post_tool_use(a, {"tool_name": "Bash", "tool_input": {"command": self.PREFIXED},
                                      "tool_response": self.response("passed"), "prompt_id": "p1"})
        self.assertIn("[norma lesson c1]", out["hookSpecificOutput"]["additionalContext"])  # the positive control
        self.assertEqual(a._ledger()["failures"], [])
        self.assertEqual(a._ledger()["cues"][0]["lesson"], {"failed": self.FAILED, "worked": self.PREFIXED})


def tally(root):
    path = root / ".norma" / "local" / "failure-tally.json"
    return json.loads(path.read_text()).get("procedures", {}) if path.exists() else {}


class ChainedFailureAttribution(unittest.TestCase):
    """A failure counts against a test step only when the evidence names that step: the line's exit when it is
    the step's own, or the runner's own report. A chain-wide exit or Claude Code's hiddenRunFailure flag alone
    names no step."""
    RUN = "python3 -m unittest discover -s tests"
    YML = "name: CI\njobs:\n  test:\n    steps:\n      - run: PYTHONPATH=src python3 -m unittest discover -s tests -v\n"

    @classmethod
    def setUpClass(cls):
        PlainTestRunnerVerdict.setUpClass()
        code, cls.failed = unittest_run("    def test_a(self):\n        self.assertEqual(1, 2)\n")
        assert code == 1 and "FAILED (failures=1)" in cls.failed, cls.failed
        cls.passed = PlainTestRunnerVerdict.runs["passed"]

    def setUp(self):
        self.root = project()
        self.a = app(self.root)

    def hidden(self, command, stdout, tid="h1"):
        return hooks.post_tool_use(self.a, {"tool_name": "Bash", "tool_input": {"command": command}, "prompt_id": "p1",
                                            "tool_response": {"stdout": stdout, "stderr": "", "hiddenRunFailure": "other"},
                                            "tool_use_id": tid})

    def test_a_passing_run_then_a_failing_cat_leaves_no_failure_against_the_tests(self):
        cat = "cat: missing.txt: No such file or directory\n"
        for n, command in enumerate((self.RUN + "; cat missing.txt", self.RUN + " && cat missing.txt",
                                     f"cd {self.root}/packages/billing && {self.RUN} 2>&1; cat missing.txt")):
            with self.subTest(command=command):
                hooks.post_tool_use_failure(self.a, {"tool_name": "Bash", "tool_input": {"command": command},
                                                     "error": "Exit code 1\n" + self.passed + cat, "prompt_id": "p1",
                                                     "tool_use_id": f"c{n}"})
                self.assertEqual(self.a._ledger().get("failures", []), [])
                self.assertEqual(tally(self.root), {})

    def test_a_failing_run_then_a_successful_cat_keeps_the_failure_its_report_shows(self):
        self.hidden(self.RUN + "; cat .github/workflows/ci.yml", self.failed + self.YML)
        self.assertEqual([(f["cmd"], f["exit"]) for f in self.a._ledger()["failures"]], [(self.RUN, None)])
        self.assertEqual([p["cmd"] for p in tally(self.root).values()], [self.RUN])  # a verified failure, by its report
        text = ok(self.a, "PYTHONPATH=src python3 -m unittest discover -s tests", stdout=self.passed)
        self.assertIn("[norma lesson c1]", text)  # the journaled failure still teaches once a real pass follows
        self.assertIn(f"`{self.RUN}` failed", text)

    def test_the_same_failure_reported_through_a_chain_wide_exit(self):
        # Both steps failed: the exit is cat's, but the runner's own report establishes the test failure.
        fail(self.a, self.RUN + "; cat missing.txt", "Exit code 1\n" + self.failed + "cat: missing.txt: No such file\n")
        self.assertEqual([(f["cmd"], f["exit"]) for f in self.a._ledger()["failures"]], [(self.RUN, None)])

    def test_a_flag_or_a_chain_exit_alone_names_no_step(self):
        self.hidden(self.RUN + "; cat .github/workflows/ci.yml", self.YML)                     # no report
        self.hidden(self.RUN + "; cat old.log", self.failed + self.passed, tid="h2")          # two reports
        self.hidden("npm test; cat .github/workflows/ci.yml", self.YML, tid="h3")              # no runner report at all
        self.hidden('npm test; cat x; echo "exit=$?"', "exit=1", tid="h4")                     # the marker is cat's
        for n, command in enumerate(("npm test; cat missing.txt", "npm test && cat missing.txt",
                                     "make setup-billing && npm test", "npm test | tee test.log", "npm test & wait")):
            fail(self.a, command, "Exit code 1\nboom")
        self.assertEqual(self.a._ledger().get("failures", []), [])
        self.assertEqual(tally(self.root), {})

    def test_a_cd_that_failed_means_the_runner_never_started(self):
        import subprocess
        command = "cd missing-package && " + self.RUN
        run = subprocess.run(["bash", "-c", command], cwd=self.root, capture_output=True, text=True)
        self.assertEqual(run.returncode, 1)
        self.assertIn("No such file or directory", run.stderr)  # bash's own cd error, no runner output
        fail(self.a, command, f"Exit code {run.returncode}\n{run.stderr}")
        self.hidden(command + ' 2>&1; echo "exit=$?"', run.stderr + "exit=1\n", tid="m1")
        self.assertEqual(self.a._ledger().get("failures", []), [])
        self.assertEqual(tally(self.root), {})
        # The control: the directory exists and the runner itself fails.
        command = "cd packages/billing && " + self.RUN
        hooks.post_tool_use_failure(self.a, {"tool_name": "Bash", "tool_input": {"command": command}, "prompt_id": "p1",
                                             "error": "Exit code 1\n" + self.failed, "tool_use_id": "c1",
                                             "cwd": str(self.root)})
        self.assertEqual([(f["cmd"], f["exit"]) for f in self.a._ledger()["failures"]], [(command, 1)])
        self.assertEqual([(p["cmd"], len(p["events"])) for p in tally(self.root).values()], [(command, 1)])

    def test_an_exit_that_is_the_steps_own_still_counts(self):
        for command in ("npm test", "cd packages/billing && npm test", "make setup; npm test", "cat input | npm test"):
            fail(self.a, command)
        self.assertEqual(sorted(f["cmd"] for f in self.a._ledger()["failures"]),
                         ["cd packages/billing && npm test", "npm test"])
        self.assertEqual(sorted(f["n"] for f in self.a._ledger()["failures"]), [1, 3])
        self.hidden(f'cd {self.root}/packages/billing && npm test 2>&1; echo "EXIT: $?"', "boom\nEXIT: 2", tid="m1")
        self.assertEqual([f["exit"] for f in self.a._ledger()["failures"] if f["cmd"].startswith("cd")], [2])


if __name__ == "__main__":
    unittest.main()
