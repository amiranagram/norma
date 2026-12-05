import json
import tempfile
import unittest
from pathlib import Path

from precedent import instructions
from precedent.secrets import SecretGuard
from precedent.service import Precedent

CLAUDE_MD = """# acme

- Use pnpm for all package scripts; never npm or yarn.
- Components are function components with named exports.

```
- Use npm in this code block, which is an example
```

<work-log>
- Use npm here, this block is not ours to touch
</work-log>
"""
PNPM = "- Use pnpm for all package scripts; never npm or yarn."


def setup():
    root = Path(tempfile.mkdtemp())
    (root / "CLAUDE.md").write_text(CLAUDE_MD)
    return Precedent(root, guard=SecretGuard(root, environ={}), session_id="s")


def rec(app, **kw):
    return app.record(json.dumps(dict({"kind": "decision", "speaker": "user"}, **kw)))


def pnpm_ref(app):
    return [l for l in instructions.candidate_lines(app.root) if "pnpm" in l["statement"]][0]["id"]


class Lines(unittest.TestCase):
    def test_only_real_instruction_lines_are_offered(self):
        lines = instructions.candidate_lines(setup().root)
        self.assertEqual([l["statement"] for l in lines],
                         ["Use pnpm for all package scripts; never npm or yarn.",
                          "Components are function components with named exports."])


class Replacement(unittest.TestCase):
    def setUp(self):
        self.a = setup()
        self.md = self.a.root / "CLAUDE.md"

    def replace(self):
        return rec(self.a, statement="Use bun for all package scripts", rationale="faster installs in CI",
                   resolution={"supersedes": [pnpm_ref(self.a)]})

    def test_conflicting_project_wide_decision_is_offered_the_human_line(self):
        out = rec(self.a, statement="Use bun for all package scripts")
        self.assertEqual(out["result"], "needs_decision")
        self.assertTrue(out["candidates"][0]["id"].startswith("md:CLAUDE.md#"))
        self.assertIn("written by a person", out["candidates"][0]["where"])

    def test_contradiction_with_mostly_shared_words_is_not_a_duplicate(self):
        out = rec(self.a, statement="Use bun for all package scripts; do not use pnpm, npm or yarn.")
        self.assertEqual(out["result"], "needs_decision")

    def test_restating_the_line_is_a_duplicate(self):
        self.assertEqual(rec(self.a, statement="Use pnpm for all package scripts, never npm or yarn")["result"], "duplicate")

    def test_explicit_supersession_replaces_the_line_in_place(self):
        out = self.replace()
        self.assertEqual(out["result"], "recorded")
        text = self.md.read_text()
        self.assertNotIn("pnpm", text.split("```")[0])
        self.assertIn("- Use bun for all package scripts Why: faster installs in CI. _(user,", text)
        self.assertEqual(text.count("Use bun"), 1)
        self.assertIn("Components are function components", text)
        self.assertIn("this block is not ours to touch", text)
        self.assertFalse((self.a.paths.rules / "global.md").exists())  # no duplicate in a rule file
        self.assertIn("CLAUDE.md (replaced the outdated line)", out["delivered_via"])

    def test_package_exception_preserves_the_broader_rule(self):
        out = rec(self.a, statement="Use npm in packages/legacy", rationale="its old lockfile",
                  scope={"paths": ["packages/legacy/**"]}, resolution={"narrows": pnpm_ref(self.a)})
        self.assertEqual(out["result"], "recorded")
        self.assertEqual(self.md.read_text(), CLAUDE_MD)
        rule = next(self.a.paths.rules.glob("packages-legacy-*.md")).read_text()
        self.assertIn('Exception to "Use pnpm for all package scripts; never npm or yarn." (CLAUDE.md): Use npm in packages/legacy', rule)

    def test_undo_restores_the_line_and_keeps_later_unrelated_edits(self):
        self.replace()
        edited = self.md.read_text().replace("named exports.", "named exports only.") + "- Keep PRs small.\n"
        self.md.write_text(edited)
        out = self.a.undo()
        self.assertEqual(out["result"], "undone")
        text = self.md.read_text()
        self.assertIn(PNPM, text)
        self.assertNotIn("Use bun", text)
        self.assertIn("named exports only.", text)
        self.assertIn("- Keep PRs small.", text)
        self.assertIn("Use bun", json.dumps([i for i in json.loads(self.a.paths.knowledge.read_text())["items"]
                                             if i["status_reason"] == "undone" if "status_reason" in i]))

    def test_undo_refuses_when_our_line_was_edited_by_hand(self):
        self.replace()
        self.md.write_text(self.md.read_text().replace("Use bun for all", "Use bun (v1.2) for all"))
        before = self.md.read_text()
        self.assertEqual(self.a.undo()["result"], "rejected")
        self.assertEqual(self.md.read_text(), before)

    def test_concurrent_change_is_detected(self):
        ref = pnpm_ref(self.a)
        self.md.write_text(CLAUDE_MD.replace("never npm or yarn", "never npm"))
        out = rec(self.a, statement="Use bun for all package scripts", resolution={"supersedes": [ref]})
        self.assertEqual(out["result"], "rejected")
        self.assertIn("never npm.", self.md.read_text())

    def test_undo_data_is_secret_checked(self):
        token = "ghp_" + "Ab3" * 12
        self.md.write_text(CLAUDE_MD.replace("never npm or yarn.", f"never npm or yarn (registry token {token})."))
        out = rec(self.a, statement="Use bun for all package scripts", resolution={"supersedes": [pnpm_ref(self.a)]})
        self.assertEqual(out["result"], "rejected")
        self.assertIn(token, self.md.read_text())  # the person's file is left alone
        for p in self.a.paths.dir.rglob("*"):
            if p.is_file():
                self.assertNotIn(token, p.read_text())

    def test_second_change_takes_over_the_same_line(self):
        first = self.replace()
        out = rec(self.a, statement="Use npm for all package scripts again", resolution={"supersedes": [first["item"]]})
        self.assertEqual(out["result"], "recorded")
        text = self.md.read_text()
        self.assertEqual(sum("package scripts" in l for l in text.split("```")[0].splitlines()), 1)
        self.assertIn("Use npm for all package scripts again", text)
        self.a.undo()
        self.assertIn("- Use bun for all package scripts", self.md.read_text())

    def test_forget_removes_our_line_and_undo_puts_it_back(self):
        first = self.replace()
        self.a.forget(first["item"])
        self.assertNotIn("Use bun", self.md.read_text())
        self.a.undo()
        lines = self.md.read_text().splitlines()
        self.assertTrue(lines[2].startswith("- Use bun for all package scripts"))


if __name__ == "__main__":
    unittest.main()
