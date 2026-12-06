"""A rule that waits for a named branch to merge gets a branch_merged condition (M8 installation pass: in the live
run Claude recorded "until the migration branch is merged" as a stated condition, which never ends by itself)."""
import json
import unittest

from test_staged import app, git, project


def rec(a, **kw):
    return a.record(json.dumps(dict({"kind": "constraint", "speaker": "user", "resolution": {"new": True},
                                     "scope": {"paths": ["migrations/legacy/**"]}, "guard": {"paths": ["migrations/legacy/**"]}}, **kw)))


class BranchMergeConditions(unittest.TestCase):
    def setUp(self):
        self.root, *_ = project(enable=False, commit_policy=False)
        self.a = app(self.root)

    def test_a_stated_condition_about_an_existing_branch_is_turned_away_with_the_condition_to_use(self):
        out = rec(self.a, statement="Do not modify files under migrations/legacy/ until the migration branch is merged.",
                  conditions=[{"type": "stated", "description": "The migration branch is merged"}])
        self.assertEqual(out["result"], "rejected")
        self.assertIn('{"type": "branch_merged", "branch": "migration"}', out["reason"])
        out = rec(self.a, statement="Do not modify files under migrations/legacy/ until the migration branch is merged.",
                  conditions=[{"type": "branch_merged", "branch": "migration"}])
        self.assertEqual(out["result"], "recorded")

    def test_a_missing_condition_is_pointed_out_when_the_statement_waits_for_a_merge(self):
        out = rec(self.a, statement="Freeze migrations/legacy/ until the `migration` branch merges.")
        self.assertEqual(out["result"], "rejected")
        self.assertIn("branch_merged", out["reason"])

    def test_nothing_is_said_when_no_such_branch_exists_or_nothing_waits_for_a_merge(self):
        for statement, conditions in [
                ("Freeze migrations/legacy/ until the payments branch is merged.", [{"type": "stated", "description": "the payments branch is merged"}]),
                ("Freeze migrations/legacy/ until the migration branch is cut.", [{"type": "stated", "description": "the migration branch is cut"}]),
                ("Never merge migrations/legacy/ by hand; the migration branch owns it.", [])]:
            with self.subTest(statement):
                self.assertEqual(rec(self.a, statement=statement, conditions=conditions)["result"], "recorded")


if __name__ == "__main__":
    unittest.main()
