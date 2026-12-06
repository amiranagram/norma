import unittest

from precedent.scope import glob_match, matches_any


class Globs(unittest.TestCase):
    def test_claude_code_rule_semantics(self):
        cases = [
            ("src/hooks/**", "src/hooks/use-x.js", True),
            ("src/hooks/**", "src/hooks/deep/use-x.js", True),
            ("src/hooks/**", "src/hooksy/a.js", False),
            ("src/hooks/**", "lib/src/hooks/a.js", False),
            ("**/*.ts", "a/b/c.ts", True),
            ("**/*.ts", "c.ts", True),
            ("*.md", "docs/readme.md", True),   # no slash: anywhere
            ("/*.md", "docs/readme.md", False),  # leading slash: root only
            ("/*.md", "readme.md", True),
            ("src/components/*.tsx", "src/components/a.tsx", True),
            ("src/components/*.tsx", "src/components/x/a.tsx", False),
            ("src/**/*.{ts,tsx}", "src/a/b.tsx", True),
            ("src/**/*.{ts,tsx}", "src/a/b.js", False),
            ("api", "api/x.ts", True),  # a bare directory name covers its contents
            ("legacy/", "legacy/old.js", True),
        ]
        for pattern, path, expected in cases:
            with self.subTest(pattern=pattern, path=path):
                self.assertEqual(glob_match(pattern, path), expected)

    def test_matches_any(self):
        self.assertTrue(matches_any(["docs/**", "src/api/**"], "src/api/x.ts"))
        self.assertFalse(matches_any([], "src/api/x.ts"))


if __name__ == "__main__":
    unittest.main()


from precedent.scope import command_matches, task_matches

RELEASE = {"triggers": ["release", "ship", "cut a version", "publish"], "exclude": ["release notes", "changelog", "shipping cost"]}


class Tasks(unittest.TestCase):
    def test_paraphrases_and_inflections_match(self):
        for prompt in ["Let's ship 1.4.0 today", "Please cut a new version", "We're releasing tomorrow, prepare it",
                       "Publish the packages", "Time to Release!"]:
            with self.subTest(prompt=prompt):
                self.assertTrue(task_matches(RELEASE, prompt))

    def test_nearby_tasks_with_similar_words_do_not(self):
        for prompt in ["Draft the release notes for 1.4", "Add an entry to the changelog", "Fix the shipping cost bug",
                       "Rename the publisher field", "Write the release-notes page"]:
            with self.subTest(prompt=prompt):
                self.assertFalse(task_matches(RELEASE, prompt))

    def test_exclusion_only_vetoes_the_overlapping_mention(self):
        self.assertTrue(task_matches(RELEASE, "Ship 1.4 and then draft the release notes"))

    def test_standalone_exclusion_vetoes_the_prompt(self):
        self.assertFalse(task_matches({"triggers": ["deploy"], "exclude": ["staging"]}, "deploy to staging"))
        self.assertTrue(task_matches({"triggers": ["deploy"], "exclude": ["staging"]}, "deploy to production"))


class Commands(unittest.TestCase):
    def test_argv_prefix_matching(self):
        self.assertTrue(command_matches(["npm version"], "npm version patch"))
        self.assertTrue(command_matches(["npm version"], "cd app && npm version minor --no-git-tag-version"))
        self.assertTrue(command_matches(["git push*"], "GIT_TRACE=1 git push origin main"))
        self.assertTrue(command_matches(["docker compose up"], "docker compose up -d"))
        self.assertFalse(command_matches(["npm version"], "npm run version-check"))
        self.assertFalse(command_matches(["npm version"], "echo npm version"))
        self.assertFalse(command_matches([], "npm version"))


from precedent.scope import area_mentioned, area_words


class Areas(unittest.TestCase):
    def test_area_words_skip_generic_segments(self):
        self.assertEqual(area_words(["packages/billing/**"]), {"billing"})
        self.assertEqual(area_words(["apps/admin-portal/src/**/*.ts"]), {"admin", "portal"})
        self.assertEqual(area_words(["src/**"]), set())

    def test_a_file_is_not_an_area(self):
        # M6.1 J4L2: a lesson scoped to ["Makefile", "tests/**"] never reached "Run the tests." because
        # "makefile" became an area the prompt had to name. Only directories are areas.
        self.assertEqual(area_words(["Makefile", "tests/**"]), set())
        self.assertEqual(area_words(["services/billing/app.py"]), {"billing"})
        self.assertTrue(area_mentioned(["Makefile", "tests/**"], "Run the tests."))

    def test_prompt_must_name_the_area(self):
        self.assertTrue(area_mentioned(["packages/billing/**"], "Add a hook to the billing package"))
        self.assertTrue(area_mentioned(["packages/billing/**"], "Billing needs an overdue-invoices hook"))
        self.assertFalse(area_mentioned(["packages/billing/**"], "Add a hook to the shop package"))
        self.assertTrue(area_mentioned(["src/**"], "anything"))  # no distinctive area: no extra condition


from precedent.scope import topic_words


class Topics(unittest.TestCase):
    def test_subject_words_leave_out_the_area_paths_and_filler(self):
        self.assertEqual(topic_words("Put billing hooks in packages/billing/src/hooks/, not src/lib.",
                                     ["billing", "billing hook"], ["packages/billing/**"]), {"hook"})
