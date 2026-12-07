"""Undo only reverts a change whose result is still current, and a plain `norma undo` reverts this
session's own last change."""
import json
import unittest

from norma.secrets import SecretGuard
from norma.service import Norma

from test_lifecycle import DAY, BinarySessions, Clock, git, rec, repo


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


class UndoFollowsTheCheckout(BinarySessions):
    """The undo log is machine-local and outlives a branch switch; the store and rule files are committed and do
    not. Undo reverts a change only where the checkout holds the state that change left."""

    def setUp(self):
        self.root = repo()
        git(self.root, "checkout", "-q", "-b", "billing")

    def commit(self, msg):
        git(self.root, "add", "-A")  # .norma/local ignores itself
        git(self.root, "commit", "-qm", msg)

    def snapshot(self):
        """Every file of the worktree Norma could touch, the undo log included."""
        return {str(p.relative_to(self.root)): p.read_bytes() for p in sorted(self.root.rglob("*"))
                if p.is_file() and ".git" not in p.relative_to(self.root).parts and p.name != "lock"}

    def undo(self, rid):
        out = self.cli("undo", rid)
        return out.returncode, json.loads(out.stdout)

    def assert_refused_untouched(self, rid, *mentions):
        before = self.snapshot()
        code, out = self.undo(rid)
        self.assertEqual((code, out["result"]), (1, "rejected"), out)
        for m in mentions:
            self.assertIn(m, out["reason"])
        self.assertIn("Nothing was undone", out["reason"])
        self.assertEqual(self.snapshot(), before)

    def test_undo_on_a_branch_without_the_rule_is_refused_and_kept_for_its_branch(self):
        rid = self.record(statement="Never edit files in gen/ by hand.", scope={"paths": ["gen/**"]})
        self.commit("billing rule")
        git(self.root, "checkout", "-q", "main")
        self.assertFalse((self.root / ".norma" / "knowledge.json").exists())

        self.assert_refused_untouched(rid, rid, "checkout")
        self.assertFalse((self.root / ".norma" / "knowledge.json").exists())
        self.assertFalse((self.root / ".claude").exists())

        git(self.root, "checkout", "-q", "billing")  # no cleanup in between
        code, out = self.undo(rid)
        self.assertEqual((code, out["result"], out["item"]), (0, "undone", rid), out)
        self.assertNotIn("Never edit files in gen/", self.status())
        self.assertEqual(self.undo(rid)[1]["result"], "rejected")  # once only

    def test_a_renamed_branch_with_the_same_contents_still_undoes(self):
        rid = self.record(statement="Never edit files in gen/ by hand.", scope={"paths": ["gen/**"]})
        self.commit("billing rule")
        git(self.root, "branch", "-qm", "billing", "invoices")
        code, out = self.undo(rid)
        self.assertEqual((code, out["result"]), (0, "undone"), out)

    def test_a_replacement_is_refused_whole_where_only_part_of_it_is_checked_out(self):
        x = self.record(statement="Deploy with make deploy-v1.", scope={})
        self.commit("v1")
        git(self.root, "branch", "only-old")  # x active, y never recorded
        y = self.record(statement="Deploy with make deploy-v2.", scope={}, resolution={"supersedes": [x]})
        self.commit("v2")
        git(self.root, "checkout", "-q", "-b", "only-new")  # y active, x missing from the store
        store = self.root / ".norma" / "knowledge.json"
        data = json.loads(store.read_text())
        data["items"] = [i for i in data["items"] if i["id"] != x]
        store.write_text(json.dumps(data, indent=2) + "\n")
        self.commit("drop v1")

        for branch, mentions in (("only-old", (y,)), ("only-new", (x,))):
            with self.subTest(branch=branch):
                git(self.root, "checkout", "-q", branch)
                self.assert_refused_untouched(y, *mentions)

        git(self.root, "checkout", "-q", "billing")
        code, out = self.undo(y)
        self.assertEqual((code, out["result"], out["restored"]), (0, "undone", [x]), out)
        self.assertIn("make deploy-v1", self.status())
        self.assertNotIn("make deploy-v2", self.status())
        self.assertEqual(self.undo(y)[1]["result"], "rejected")


if __name__ == "__main__":
    unittest.main()
