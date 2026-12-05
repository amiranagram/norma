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
