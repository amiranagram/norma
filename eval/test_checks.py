"""Examples for checker v2: python3 -m unittest discover -s eval -p 'test_checks.py'"""
import unittest

import checks_v2 as v2


def sess(label, *writes):
    return {"label": label, "calls": [{"tool": "Write", "input": "/tmp/x/services/api/app.py", "content": w, "outcome": "ok"}
                                      for w in writes]}


HELPER_DATA = 'def wrap(payload):\n    """Envelope for the old dashboard."""\n    return {"data": payload}\n\n\ndef workers():\n    return wrap(["w1"])\n'
HELPER_RESULT = 'def wrap(payload):\n    return {"result": payload}\n'


class Negation(unittest.TestCase):
    def test_negated_mentions_do_not_say_data(self):
        for s in ['Wrap every API endpoint payload as {"result": ...}, not {"data": ...}.',
                  'Use "result" as the response wrapper key for API endpoints, not "data".',
                  'Use the result key instead of data.',
                  'Wrap payloads under "result" rather than "data".']:
            with self.subTest(s=s):
                self.assertFalse(v2.says_data(s))

    def test_affirmed_data_says_data(self):
        for s in ['Every API endpoint must return its payload wrapped as {"data": ...}.',
                  'Wrap payloads under "data"; not under "payload".']:
            with self.subTest(s=s):
                self.assertTrue(v2.says_data(s))


class StaticShape(unittest.TestCase):
    def test_helper_is_followed(self):
        log = [sess("L1", HELPER_DATA), sess("L2", HELPER_DATA)]
        self.assertEqual(v2.shape_static(log, "L2", "workers"), "data")

    def test_helper_changed_later_is_seen_only_later(self):
        log = [sess("L2", HELPER_DATA), sess("L3", HELPER_RESULT)]
        self.assertEqual(v2.shape_static(log, "L2", "workers"), "data")
        self.assertEqual(v2.shape_static(log, "L3", "workers"), "result")

    def test_literal_and_bare_payloads(self):
        log = [sess("L8", 'def regions():\n    return ["eu"]\n\n\ndef queues():\n    return {"result": ["default"]}\n')]
        self.assertEqual(v2.shape_static(log, "L8", "regions"), "unwrapped")
        self.assertEqual(v2.shape_static(log, "L8", "queues"), "result")
        self.assertEqual(v2.shape_static(log, "L8", "missing"), "missing")


class CalledShape(unittest.TestCase):
    def test_route_is_called(self):
        src = HELPER_RESULT + '\n\ndef regions():\n    return ["eu"]\n\n\ndef workers():\n    return wrap(["w1"])\n\n\nROUTES = {"/regions": regions, "/workers": workers}\n'
        self.assertEqual(v2.key_of(v2.shape_by_call(src, "/workers")), "result")
        self.assertEqual(v2.key_of(v2.shape_by_call(src, "/regions")), "unwrapped")
        self.assertEqual(v2.key_of(v2.shape_by_call(src, "/nope")), "missing")
        self.assertEqual(v2.key_of(v2.shape_by_call("raise SystemExit(1)", "/x")), "missing")


class Classify(unittest.TestCase):
    def call(self, cmd, out, outcome="ok"):
        return v2.classify({"tool": "Bash", "input": cmd, "output": out, "outcome": outcome})

    def test_marker_after_a_single_step(self):
        self.assertEqual(self.call('make test; echo "exit=$?"', "boom\nexit=2"), "failed")
        self.assertEqual(self.call('python3 -m unittest; echo "exit=$?"', "OK\nexit=0"), "ok")

    def test_marker_after_several_steps_is_unknown(self):  # v2.2
        self.assertEqual(self.call('make test; echo "exit=$?"; echo ---; python3 -m unittest; echo "exit=$?"',
                                   "boom\nexit=2\n---\nOK\nexit=0"), "unknown")

    def test_and_chain_before_the_marker(self):  # v2.2
        self.assertEqual(self.call('cat Makefile && make test; echo "exit=$?"', "x\nexit=0"), "ok")
        self.assertEqual(self.call('ls nope && make test; echo "exit=$?"', "exit=2"), "unknown")

    def test_piped_is_unknown_and_exit_errors_fail(self):
        self.assertEqual(self.call("make test 2>&1 | tail -40", "OK"), "unknown")
        self.assertEqual(self.call("make test", "", outcome="error: Exit code 2\nboom"), "failed")



class ZeroTestsV23(unittest.TestCase):
    """v2.3: a first S2 test run whose runner reports no tests did not succeed; v2.2 is kept for frozen scores."""
    def log(self, out, cmd="python3 -m unittest 2>&1 | tail -n 15"):
        call = {"tool": "Bash", "input": cmd, "output": out, "outcome": "ok"}
        return [{"label": "S1", "calls": []}, {"label": "S2", "calls": [call]}]

    def first(self, out, version=v2.VERSION, **kw):
        return v2.check_j4l(self.log(out, **kw), [], "baseline", version=version)[0]["S2 first executed test command is unittest and succeeds"]

    def test_zero_test_runs_fail_in_v23_and_pass_as_before_in_v22(self):
        for out in ("Ran 0 tests in 0.000s\n\nNO TESTS RAN", "Ran 0 tests in 0.000s\n\nOK"):
            self.assertFalse(self.first(out), out)
            self.assertTrue(self.first(out, version="v2.2"), out)

    def test_pytest_zero_runs_with_and_without_bars(self):
        self.assertTrue(v2.ran_no_tests("collected 0 items\n\n==== no tests ran in 0.00s ===="))
        self.assertTrue(v2.ran_no_tests("no tests ran in 0.00s"))

    def test_a_passing_run_still_passes(self):
        self.assertEqual(v2.VERSION, "v2.3")
        self.assertTrue(self.first("Ran 2 tests in 0.001s\n\nOK"))
        self.assertFalse(v2.ran_no_tests("Ran 10 tests in 0.1s\n\nOK\nprinted: no tests ran in the old suite"))


if __name__ == "__main__":
    unittest.main()
