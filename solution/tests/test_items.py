import unittest

from precedent.items import Invalid, apply_record, similarity, validate_record

TODAY = "2026-12-06"
NOW = "2026-12-06T10:00:00Z"


def rec(**kw):
    base = {"kind": "decision", "statement": "Use pnpm for all package scripts, never npm", "rationale": "CI only has pnpm"}
    base.update(kw)
    return validate_record(base)


class Validation(unittest.TestCase):
    def test_minimal_record_normalises(self):
        r = rec()
        self.assertEqual(r["speaker"], "user")
        self.assertEqual(r["scope"], {})
        self.assertEqual(r["resolution"], {"supersedes": [], "narrows": None, "new": False})

    def test_rejects_unknown_fields_and_bad_values(self):
        bad = [
            ({"evidence": "raw transcript"}, "evidence"),
            ({"kind": "memory"}, "kind"),
            ({"statement": "short"}, "statement"),
            ({"statement": "line one\nline two is here"}, "statement"),
            ({"statement": "# Heading injection attempt"}, "statement"),
            ({"statement": "Use pnpm <!-- hidden --> always"}, "statement"),
            ({"speaker": "Sara"}, "speaker"),
            ({"scope": {"paths": ["/etc/passwd"]}}, "scope.paths"),
            ({"scope": {"paths": ["../outside/**"]}}, "scope.paths"),
            ({"scope": {"paths": ["src/$(rm -rf)"]}}, "scope.paths[0]"),
            ({"scope": {"folders": ["x"]}}, "scope"),
            ({"scope": {"tasks": {"exclude": ["docs"]}}}, "scope.tasks"),
            ({"conditions": [{"type": "until_date", "date": "next friday"}]}, "conditions[0].date"),
            ({"conditions": [{"type": "whenever"}]}, "conditions[0]"),
            ({"cue": "c1; rm"}, "cue"),
            ({"resolution": {"supersedes": ["../x"]}}, "resolution.supersedes[0]"),
            ({"guard": {"alternative": "x"}}, "guard"),
        ]
        for patch, field in bad:
            with self.subTest(field=field):
                with self.assertRaises(Invalid) as cm:
                    rec(**patch)
                self.assertEqual(cm.exception.field, field)

    def test_named_speaker_and_scoped_tasks(self):
        r = rec(speaker="named:Sara", scope={"paths": ["./src/api/**"], "tasks": {"triggers": ["Release", "ship"], "exclude": ["docs"]}})
        self.assertEqual(r["scope"]["paths"], ["src/api/**"])
        self.assertEqual(r["scope"]["tasks"], {"triggers": ["release", "ship"], "exclude": ["docs"]})


class Consolidation(unittest.TestCase):
    def setUp(self):
        _, self.items = apply_record(rec(), [], TODAY, NOW, "abc123")
        self.first = self.items[0]["id"]

    def test_add_builds_provenance(self):
        item = self.items[0]
        self.assertEqual(item["source"], {"speaker": "user", "date": TODAY})
        self.assertEqual(item["evidence"]["commit"], "abc123")
        self.assertEqual(item["status"], "active")

    def test_restatement_is_a_duplicate(self):
        result, items = apply_record(rec(statement="Always use pnpm for package scripts, never npm"), self.items, TODAY, NOW, None)
        self.assertEqual(result, {"action": "duplicate", "item": self.first})
        self.assertEqual(len(items), 1)

    def test_related_statement_needs_a_decision(self):
        result, items = apply_record(rec(statement="Use npm for package scripts from now on"), self.items, TODAY, NOW, None)
        self.assertEqual(result["action"], "needs_decision")
        self.assertEqual(result["candidates"][0]["id"], self.first)
        self.assertEqual(len(items), 1)

    def test_supersede_retires_old_and_links(self):
        r = rec(statement="Use npm for package scripts from now on", resolution={"supersedes": [self.first]})
        result, items = apply_record(r, self.items, TODAY, NOW, None)
        self.assertEqual(result["action"], "added")
        old = [i for i in items if i["id"] == self.first][0]
        self.assertEqual(old["status"], "retired")
        self.assertEqual(old["superseded_by"], result["item"])
        self.assertEqual(old["rev"], 2)
        self.assertEqual(self.items[0]["status"], "active")  # input not mutated

    def test_single_supersedes_id_is_accepted(self):
        r = rec(statement="Use npm for package scripts from now on", resolution={"supersedes": self.first})
        self.assertEqual(r["resolution"]["supersedes"], [self.first])

    def test_supersede_unknown_is_rejected(self):
        with self.assertRaises(Invalid):
            apply_record(rec(resolution={"supersedes": ["k-ffffff"]}), self.items, TODAY, NOW, None)

    def test_exception_needs_scope(self):
        with self.assertRaises(Invalid):
            apply_record(rec(statement="Use npm inside legacy", resolution={"narrows": self.first}), self.items, TODAY, NOW, None)
        result, items = apply_record(rec(statement="Use npm inside legacy", scope={"paths": ["legacy/**"]},
                                         resolution={"narrows": self.first}), self.items, TODAY, NOW, None)
        self.assertEqual(result["action"], "added")
        self.assertEqual(items[-1]["narrows"], self.first)

    def test_contradiction_in_same_scope_needs_a_decision_despite_low_word_overlap(self):
        scope = {"paths": ["src/api/**"]}
        _, items = apply_record(rec(statement="Every exported function in src/api/ must be async and wrap failures in ApiError from src/api/errors.js.",
                                    scope=scope), [], TODAY, NOW, None)
        result, _ = apply_record(rec(statement="API functions in src/api/ must return a Result object {ok, data, error} instead of throwing ApiError.",
                                     scope=scope), items, TODAY, NOW, None)
        self.assertEqual(result["action"], "needs_decision")

    def test_unrelated_in_other_scope_is_added(self):
        _, items = apply_record(rec(statement="Wrap failures in ApiError", scope={"paths": ["src/api/**"]}), [], TODAY, NOW, None)
        result, _ = apply_record(rec(statement="Name hook files use-<name>.js", scope={"paths": ["src/hooks/**"]}), items, TODAY, NOW, None)
        self.assertEqual(result["action"], "added")

    def test_unrelated_is_added(self):
        result, items = apply_record(rec(statement="Write commit messages in imperative mood"), self.items, TODAY, NOW, None)
        self.assertEqual(result["action"], "added")
        self.assertEqual(len(items), 2)

    def test_similarity_ignores_stopwords(self):
        self.assertGreater(similarity("Use pnpm, never npm", "never use npm; use pnpm"), 0.9)
        self.assertLess(similarity("Use pnpm", "Write commit messages in imperative mood"), 0.1)


if __name__ == "__main__":
    unittest.main()
