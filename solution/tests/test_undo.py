"""Undo only reverts a change whose result is still current, and a plain `norma undo` reverts this
session's own last change (M7 review: an older undo revived a rule beside its newer replacement, and one
session's `norma undo` reverted another session's rule)."""
import json
import unittest

from norma.secrets import SecretGuard
from norma.service import Norma

from test_lifecycle import DAY, Clock, rec, repo


def session(root, sid):
    return Norma(root, guard=SecretGuard(root, environ={}), now=Clock(DAY), session_id=sid)


def active(app):
    return sorted(i["statement"] for i in json.loads(app.paths.knowledge.read_text())["items"] if i["status"] == "active")


class OnlyTheCurrentStateCanBeUndone(unittest.TestCase):
    def setUp(self):
        self.a = session(repo(), "s1")
        self.x = rec(self.a, statement="Deploy with make deploy-v1.", scope={})["item"]
        self.y = rec(self.a, statement="Deploy with make deploy-v2.", scope={}, resolution={"supersedes": [self.x]})["item"]
        self.z = rec(self.a, statement="Deploy with make deploy-v3.", scope={}, resolution={"supersedes": [self.y]})["item"]

    def test_undoing_an_older_revision_is_refused_while_a_newer_one_holds(self):
        out = self.a.undo(self.x)
        self.assertEqual(out["result"], "rejected")
        self.assertIn(self.z, out["reason"])
        self.assertEqual(active(self.a), ["Deploy with make deploy-v3."])

    def test_undoing_newest_first_still_walks_back_the_chain(self):
        self.assertEqual(self.a.undo()["result"], "undone")
        self.assertEqual(active(self.a), ["Deploy with make deploy-v2."])
        self.assertEqual(self.a.undo(self.x)["result"], "undone")
        self.assertEqual(active(self.a), ["Deploy with make deploy-v1."])

    def test_a_later_unrelated_change_does_not_block_undo(self):
        rec(self.a, statement="Never edit files in gen/ by hand.", scope={"paths": ["gen/**"]})
        self.assertEqual(self.a.undo(self.z)["result"], "undone")
        self.assertEqual(active(self.a), ["Deploy with make deploy-v2.", "Never edit files in gen/ by hand."])


class PlainUndoIsPerSession(unittest.TestCase):
    def setUp(self):
        self.root = repo()
        self.a, self.b = session(self.root, "sA"), session(self.root, "sB")
        self.r1 = rec(self.a, statement="Use pnpm for installs.", scope={})["item"]
        self.r2 = rec(self.b, statement="Never edit files in gen/ by hand.", scope={"paths": ["gen/**"]})["item"]

    def test_it_reverts_this_sessions_last_change_not_a_later_one_from_another_session(self):
        out = self.a.undo()
        self.assertEqual((out["result"], out["item"]), ("undone", self.r1))
        self.assertEqual(active(self.a), ["Never edit files in gen/ by hand."])

    def test_a_session_without_changes_is_told_which_change_to_name(self):
        out = session(self.root, "sC").undo()
        self.assertEqual(out["result"], "rejected")
        self.assertIn(f"norma undo {self.r2}", out["reason"])
        self.assertEqual(len(active(self.a)), 2)

    def test_naming_the_rule_still_works_across_sessions(self):
        self.assertEqual(self.a.undo(self.r2)["result"], "undone")
        self.assertEqual(active(self.a), ["Use pnpm for installs."])

    def test_without_a_session_it_reverts_the_latest_change_as_before(self):
        out = session(self.root, "").undo()
        self.assertEqual((out["result"], out["item"]), ("undone", self.r2))

    def test_another_sessions_later_revision_blocks_this_sessions_undo(self):
        rec(self.b, statement="Use bun for installs.", scope={}, resolution={"supersedes": [self.r1]})
        out = self.a.undo()
        self.assertEqual(out["result"], "rejected")
        self.assertEqual(active(self.a), ["Never edit files in gen/ by hand.", "Use bun for installs."])


if __name__ == "__main__":
    unittest.main()
