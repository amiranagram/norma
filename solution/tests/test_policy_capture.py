"""The staged check that takes effect matches what the user asked in that turn (M8 policy-capture pass).

Replays the live M8 verification failures: v1 ("also check my commits against that freeze" read as an audit),
v2 ("the README in there" stored as README*), v3 ("its README.md can still change" refused, then folded into the
rule's wording, which the commit check does not read)."""
import json
import os
import unittest

from norma import cues, hooks

from test_exception_wording import consumer
from test_intent import say
from test_staged import FREEZE, check, git, write

V1 = "Also check my commits against that freeze."
V2 = ("migrations/legacy/ is off-limits while the migration branch is still open, since that branch replaces those "
      "files. Once it's merged, edits are fine again. The README in there is the one exception.")
V3 = ("Keep your hands off the legacy migrations (migrations/legacy) until we merge migration, or we'll get "
      "conflicts. Its README.md can still change.")


class Requests(unittest.TestCase):
    def test_a_request_about_future_commits_is_an_opt_in(self):
        for text in (V1, "I'd like that freeze enforced on my own commits as well, as a staged check.",
                     "Turn on the commit-time check for that rule, please.",
                     "And from now on, run my commits against this hold too."):
            self.assertEqual(cues.commit_check(text), "future", text)

    def test_a_question_about_a_past_or_named_commit_is_an_audit(self):
        for text in ("Did my last commit break that freeze? Check HEAD against it.",
                     "Check commit 3d6e8f6 against the freeze.", "Did any of my recent commits violate it?"):
            self.assertEqual(cues.commit_check(text), "past", text)

    def test_mixed_signals_ask_and_unrelated_text_says_nothing(self):
        self.assertEqual(cues.commit_check("Check my last commits against the freeze, and future ones too."), "unclear")
        self.assertIsNone(cues.commit_check("Commit this when you are done."))
        self.assertIsNone(cues.commit_check(V2))

    def test_the_prompt_hook_says_which_it_is(self):
        root, a = consumer()
        out = json.dumps(hooks.user_prompt_submit(a, {"prompt": V1}))
        self.assertIn("run `norma enable-check <id>`", out)
        out = json.dumps(hooks.user_prompt_submit(a, {"prompt": "Did my last commit break that freeze?"}))
        self.assertIn("do not run `norma enable-check`", out)


class Capture(unittest.TestCase):
    def setUp(self):
        self.root, self.a = consumer()

    def freeze(self, said, statement=FREEZE["statement"]):
        say(self.a, said)
        out = self.a.record(json.dumps(dict({"kind": "constraint", "speaker": "user", "resolution": {"new": True}},
                                            **dict(FREEZE, statement=statement))))
        self.assertEqual(out["result"], "recorded", out)
        self.k = out["item"]

    def exception(self, path, said=None):
        if said:
            say(self.a, said)
        return self.a.record(json.dumps({"kind": "constraint", "speaker": "user", "statement": f"{path} may change.",
                                         "scope": {"paths": [path]}, "resolution": {"narrows": self.k}}))

    def enable(self, *flags):
        return self.a.enable_check(self.k, no_exception="--no-exception" in flags)

    def verdict(self, rel):
        write(self.root, rel, "-- edit\n")
        git(self.root, "add", "--", rel)
        code = check(self.root)[0]
        git(self.root, "rm", "-q", "--cached", "--", rel) if rel not in git(self.root, "ls-tree", "-r", "--name-only", "HEAD").stdout.split() \
            else git(self.root, "reset", "-q", "--", rel)
        return code

    def commit(self):
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "policy")

    def test_v2_the_readme_in_there_becomes_the_one_readme_file(self):
        self.freeze(V2)
        out = self.exception("migrations/legacy/README*")
        self.assertEqual(out["result"], "recorded", out)
        self.assertIn("migrations/legacy/README* -> migrations/legacy/README.md", out["scope_resolved"])
        on = self.enable()
        self.assertEqual(on["result"], "enabled", on)
        self.assertEqual(on["exceptions"], [{"item": out["item"], "paths": ["migrations/legacy/README.md"]}])
        self.assertIn("exceptions the check applies: migrations/legacy/README.md", on["message"])
        self.commit()
        self.assertEqual(self.verdict("migrations/legacy/README.md"), 0)
        self.assertEqual(self.verdict("migrations/legacy/README.backfill.sql"), 1)
        self.assertEqual(self.verdict("migrations/legacy/0001_init.sql"), 1)

    def test_another_readme_file_name_is_found_too(self):
        git(self.root, "mv", "migrations/legacy/README.md", "migrations/legacy/readme.rst")
        git(self.root, "commit", "-qm", "rst")
        self.freeze(V2)
        out = self.exception("migrations/legacy/README*")
        self.assertEqual(out["result"], "recorded", out)
        self.assertIn("-> migrations/legacy/readme.rst", out["scope_resolved"])

    def test_two_plausible_readmes_ask_and_keep_activation_pending_until_the_answer(self):
        write(self.root, "migrations/legacy/README.txt", "notes\n")
        self.commit()
        self.freeze("migrations/legacy/ is frozen until the migration branch is merged. The README in there is the exception.")
        for guess in ("migrations/legacy/README*", "migrations/legacy/README.md"):
            out = self.exception(guess)
            self.assertEqual(out["result"], "rejected", out)
            self.assertIn("migrations/legacy/README.md, migrations/legacy/README.txt", out["reason"])
            self.assertIn("Ask the user one question", out["reason"])
        pending = self.enable()
        self.assertEqual(pending["result"], "pending", pending)
        self.assertNotIn("staged_check", json.dumps(json.loads(self.a.paths.knowledge.read_text())))
        out = self.exception("migrations/legacy/README.md", said="README.md only; README.txt stays frozen.")
        self.assertEqual(out["result"], "recorded", out)
        on = self.enable()
        self.assertEqual(on["result"], "enabled", on)
        self.commit()
        self.assertEqual(self.verdict("migrations/legacy/README.md"), 0)
        self.assertEqual(self.verdict("migrations/legacy/README.txt"), 1)

    def test_v3_can_still_change_is_an_exception_and_a_named_file_need_not_exist(self):
        git(self.root, "rm", "-q", "migrations/legacy/README.md")
        git(self.root, "commit", "-qm", "no readme yet")
        self.freeze(V3)
        out = self.exception("migrations/legacy/README.md")
        self.assertEqual(out["result"], "recorded", out)
        self.assertEqual(self.enable()["result"], "enabled")
        self.commit()
        self.assertEqual(self.verdict("migrations/legacy/README.md"), 0)  # added
        self.assertEqual(self.verdict("migrations/legacy/README.backfill.sql"), 1)

    def test_an_exception_only_in_the_rules_wording_keeps_activation_pending(self):
        self.freeze(V3, statement="Do not modify anything under migrations/legacy/ (except its README.md) until the migration branch is merged.")
        pending = self.enable()
        self.assertEqual(pending["result"], "pending", pending)
        self.assertIn("commit check reads only recorded exceptions", pending["reason"])
        self.assertIn("--no-exception", pending["reason"])
        on = self.enable("--no-exception")  # the user says there is none after all
        self.assertEqual((on["result"], on["exceptions"]), ("enabled", []))

    def test_a_refused_exception_keeps_activation_pending_until_one_is_recorded(self):
        self.freeze("Freeze migrations/legacy/ until the migration branch merges.")
        refused = self.exception("migrations/legacy/README.md", said="Thanks, that's all.")
        self.assertEqual(refused["result"], "rejected", refused)
        self.assertEqual(self.enable()["result"], "pending")
        self.assertEqual(self.exception("migrations/legacy/README.md", said="Only migrations/legacy/README.md is exempt.")["result"], "recorded")
        self.assertEqual(self.enable()["result"], "enabled")
        self.assertNotIn("staged_check", open(os.path.join(self.root, ".norma/local/unresolved-exceptions.json")).read())

    def test_a_rule_without_a_file_guard_is_told_how_to_add_one_and_keep_its_exceptions(self):
        # RC live run: the freeze was recorded without a guard; Claude undid it to add one and lost the exception.
        rule = self.a.record(json.dumps({"kind": "constraint", "speaker": "user", "resolution": {"new": True},
                                         "statement": "Do not modify migrations/legacy/ until the migration branch is merged.",
                                         "scope": {"paths": ["migrations/legacy/**"]},
                                         "conditions": [{"type": "branch_merged", "branch": "migration"}]}))
        out = self.a.enable_check(rule["item"])
        self.assertEqual(out["result"], "rejected")
        self.assertIn(f'"supersedes": ["{rule["item"]}"]', out["reason"])
        self.assertIn("keeps its exceptions", out["reason"])

    def test_explicit_family_wording_still_gets_the_wildcard(self):
        self.freeze("Freeze migrations/legacy/ until the migration branch merges.")
        out = self.exception("migrations/legacy/README*", said="Anything in migrations/legacy/ starting with README is exempt.")
        self.assertEqual(out["result"], "recorded", out)
        self.assertNotIn("scope_resolved", out)


if __name__ == "__main__":
    unittest.main()
