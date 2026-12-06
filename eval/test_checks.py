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


if __name__ == "__main__":
    unittest.main()
