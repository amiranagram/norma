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

    def test_paraphrased_revision_of_a_scoped_rule_is_offered_even_unscoped(self):
        # M6 evaluation, after2 LONG trial 1: the exact pair that left two active rules.
        old = rec(statement="Until the dashboard-v2 branch is merged, every API endpoint must return its payload wrapped as {\"data\": ...}.",
                  speaker="named:Dana", scope={"paths": ["services/api/**"]})
        _, items = apply_record(old, [], TODAY, NOW, None)
        new = rec(statement="Use \"result\" as the response wrapper key for API endpoints, not \"data\".", speaker="named:Dana")
        result, _ = apply_record(new, items, TODAY, NOW, None)
        self.assertEqual(result["action"], "needs_decision")
        self.assertEqual(result["candidates"][0]["id"], items[0]["id"])
        same_scope = rec(statement=new["statement"], speaker="named:Dana", scope={"paths": ["services/api/**"]})
        self.assertEqual(apply_record(same_scope, items, TODAY, NOW, None)[0]["action"], "needs_decision")

    def test_superseding_a_rule_keeps_its_exceptions_on_the_new_rule(self):
        _, items = apply_record(rec(statement="Every API endpoint wraps its payload as {\"items\": ...}.", speaker="named:Lena",
                                    scope={"paths": ["services/api/**"]}), [], TODAY, NOW, None)
        parent = items[0]["id"]
        _, items = apply_record(rec(statement="Endpoints under services/api/internal/ return bare payloads.",
                                    scope={"paths": ["services/api/internal/**"]}, resolution={"narrows": parent}), items, TODAY, NOW, None)
        exc = items[-1]["id"]
        result, items = apply_record(rec(statement="Every API endpoint wraps its payload as {\"records\": ...}.", speaker="named:Lena",
                                         scope={"paths": ["services/api/**"]}, resolution={"supersedes": [parent]}), items, TODAY, NOW, None)
        new = result["item"]
        by = {i["id"]: i for i in items}
        self.assertEqual([i["id"] for i in items if i["status"] == "active" and not i.get("narrows")], [new])
        self.assertEqual(by[parent]["superseded_by"], new)
        self.assertEqual(by[new]["source"]["speaker"], "named:Lena")
        self.assertIn(f"supersedes {parent}", " ".join(r["change"] for r in by[new]["revisions"]))
        self.assertEqual(by[exc]["status"], "active")
        self.assertEqual(by[exc]["narrows"], new)
        self.assertIn(f"now narrows {new}", by[exc]["revisions"][-1]["change"])

    def test_a_revision_without_conditions_keeps_the_end_conditions_of_what_it_supersedes(self):
        # M6.1 variation: "Lena changed it: ... records instead of items" was recorded with no condition,
        # so the revised rule outlived the merge that ended the original.
        cond = [{"type": "branch_merged", "branch": "partner-api"}]
        _, items = apply_record(rec(statement="Every API endpoint wraps its payload as {\"items\": ...}.", conditions=cond),
                                [], TODAY, NOW, None)
        old = items[0]["id"]
        result, items = apply_record(rec(statement="Every API endpoint wraps its payload as {\"records\": ...}.",
                                         resolution={"supersedes": [old]}), items, TODAY, NOW, None)
        new = [i for i in items if i["id"] == result["item"]][0]
        self.assertEqual(new["conditions"], cond)
        self.assertEqual(result["kept_conditions"], old)
        # Stating a condition (or none on a rule that had none) is respected as given.
        result, items2 = apply_record(rec(statement="Every API endpoint wraps its payload as {\"rows\": ...}.",
                                          conditions=[{"type": "until_date", "date": "2026-12-31"}],
                                          resolution={"supersedes": [result["item"]]}), items, TODAY, NOW, None)
        self.assertEqual([i for i in items2 if i["id"] == result["item"]][0]["conditions"][0]["type"], "until_date")

    def test_an_exception_with_the_same_scope_as_its_rule_is_refused(self):
        # M6.1 final LONG t3: a revision recorded as `narrows` with the parent's own scope left two active rules.
        _, items = apply_record(rec(statement="Wrap every API payload as {\"data\": ...}.", scope={"paths": ["services/api/**"]}),
                                [], TODAY, NOW, None)
        with self.assertRaises(Invalid) as e:
            apply_record(rec(statement="Use \"result\" as the wrapper key, not \"data\".", scope={"paths": ["services/api/**"]},
                             resolution={"narrows": items[0]["id"]}), items, TODAY, NOW, None)
        self.assertIn("supersedes", str(e.exception))
        result, _ = apply_record(rec(statement="Internal endpoints return bare payloads.",
                                     scope={"paths": ["services/api/internal/**"]}, resolution={"narrows": items[0]["id"]}),
                                 items, TODAY, NOW, None)
        self.assertEqual(result["action"], "added")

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
