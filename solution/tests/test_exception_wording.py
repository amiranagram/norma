"""An exception is as wide as the user's words (M8 verification pass).

"Only migrations/legacy/README.md is exempt." names one file. In the M8 installation run Claude scoped a README
exception as migrations/legacy/README*, which would also let README.backfill.sql through the commit check. A
user who names a family ("anything starting with README", "README*") gets the family."""
import json
import unittest

from norma.secrets import SecretGuard
from norma.service import Norma

from test_intent import say
from test_lifecycle import DAY, Clock
from test_staged import FREEZE, check, git, write, project as staged_project

EXACT = "Only migrations/legacy/README.md is exempt."


def consumer():
    root, *_ = staged_project(enable=False, commit_policy=False)
    git(root, "checkout", "-q", "--", ".")
    git(root, "clean", "-qfdx")  # the fixture's own rule and exception go: this test records its own
    a = Norma(root, guard=SecretGuard(root, environ={}), now=Clock(DAY), session_id="s1")
    return root, a


class Wording(unittest.TestCase):
    def setUp(self):
        self.root, self.a = consumer()
        say(self.a, "Freeze migrations/legacy/ until the migration branch merges; it rewrites those files.")
        out = self.rec(dict(FREEZE, resolution={"new": True}))
        self.assertEqual(out["result"], "recorded", out)
        self.k = out["item"]

    def rec(self, record):
        return self.a.record(json.dumps(dict({"kind": "constraint", "speaker": "user"}, **record)))

    def exception(self, said, path):
        say(self.a, said)
        return self.rec({"statement": f"{path} may still be edited.", "scope": {"paths": [path]},
                         "resolution": {"narrows": self.k}})

    def commit_policy(self):
        self.assertEqual(self.a.enable_check(self.k)["result"], "enabled")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "norma policy")

    def verdict(self, rel):
        write(self.root, rel, "-- edit\n")
        git(self.root, "add", "--", rel)
        code = check(self.root)[0]
        git(self.root, "reset", "-q", "--", rel)
        return code

    def test_the_exact_file_the_user_named_passes_and_its_neighbour_does_not(self):
        self.assertEqual(self.exception(EXACT, "migrations/legacy/README.md")["result"], "recorded")
        self.commit_policy()
        self.assertEqual(self.verdict("migrations/legacy/README.md"), 0)
        self.assertEqual(self.verdict("migrations/legacy/README.backfill.sql"), 1)

    def test_a_wildcard_wider_than_the_named_file_is_turned_away_with_the_file_to_use(self):
        out = self.exception(EXACT, "migrations/legacy/README*")
        self.assertEqual(out["result"], "rejected", out)
        self.assertIn("migrations/legacy/README.md", out["reason"])
        stored = json.loads(self.a.paths.knowledge.read_text())["items"]
        self.assertEqual([i["id"] for i in stored if i.get("narrows")], [])  # nothing was kept
        retry = self.rec({"statement": "migrations/legacy/README.md may still be edited.",
                          "scope": {"paths": ["migrations/legacy/README.md"]}, "resolution": {"narrows": self.k}})
        self.assertEqual(retry["result"], "recorded", retry)
        self.commit_policy()
        self.assertEqual(self.verdict("migrations/legacy/README.md"), 0)
        self.assertEqual(self.verdict("migrations/legacy/README.backfill.sql"), 1)

    def test_an_explicitly_broader_exception_lets_the_whole_family_through(self):
        for said in ("Anything in migrations/legacy/ whose name starts with README is exempt, "
                     "e.g. README.md and README.backfill.sql.",
                     "Files matching migrations/legacy/README* are exempt."):
            with self.subTest(said):
                self.setUp()
                out = self.exception(said, "migrations/legacy/README*")
                self.assertEqual(out["result"], "recorded", out)
                self.commit_policy()
                self.assertEqual(self.verdict("migrations/legacy/README.md"), 0)
                self.assertEqual(self.verdict("migrations/legacy/README.backfill.sql"), 0)
                self.assertEqual(self.verdict("migrations/legacy/0001_init.sql"), 1)

    def test_a_file_named_without_its_folder_still_counts_as_one_file(self):
        out = self.exception("Its README.md is the only exception.", "migrations/legacy/README*")
        self.assertEqual(out["result"], "rejected", out)
        self.assertIn("migrations/legacy/README.md", out["reason"])


if __name__ == "__main__":
    unittest.main()
