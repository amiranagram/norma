"""While its rule needs review, an exception waits with it: not alone in rule files, hook delivery or
enforcement, and it resumes when the rule is confirmed (M7 consistency pass)."""
import json
import unittest

from norma import enforce, hooks, items as domain, projector

from test_lifecycle import app_for, git, item, rec, repo, rule_text


class ExceptionWaitsForItsRule(unittest.TestCase):
    def setUp(self):
        self.root = repo()
        (self.root / "ops").mkdir()
        (self.root / "ops" / "freeze.txt").write_text("frozen\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "freeze")
        self.a = app_for(self.root)
        self.p = rec(self.a, statement="While ops/freeze.txt is in place, never run scripts/release.sh directly.",
                     scope={"commands": ["scripts/release.sh"], "paths": ["scripts/**"]},
                     guard={"commands": ["scripts/release.sh"], "alternative": "make release", "block": True})["item"]
        self.x = rec(self.a, statement="Dry runs are fine: scripts/release.sh --dry-run may run directly.",
                     scope={"commands": ["scripts/release.sh --dry-run"], "paths": ["scripts/**"]},
                     resolution={"narrows": self.p})["item"]
        self.u = rec(self.a, statement="Invoices in src/ use integer cents.", scope={"paths": ["src/**"]})["item"]
        self.assertIn(self.x, rule_text(self.a))
        git(self.root, "rm", "-q", "ops/freeze.txt")  # the file the rule names is gone: it needs review
        git(self.root, "commit", "-qm", "unfreeze")
        self.a.check_lifecycle()
        self.assertEqual(item(self.a, self.p)["status"], "needs-review")

    def test_not_alone_in_rule_files(self):
        self.assertNotIn(self.x, rule_text(self.a))
        self.assertNotIn("--dry-run", rule_text(self.a))
        self.assertIn(self.u, rule_text(self.a))

    def test_not_delivered_by_hooks(self):
        self.assertEqual(self.a.deliver_for_command("scripts/release.sh --dry-run rc1"), [])
        self.assertEqual(self.a.deliver_for_prompt("do a dry run of the release with scripts/release.sh --dry-run"), [])
        out = hooks.pre_tool_use(self.a, {"tool_name": "Bash", "tool_input": {"command": "scripts/release.sh --dry-run rc1"},
                                          "cwd": str(self.root), "session_id": "s1"})
        self.assertNotIn("exception", json.dumps(out or {}))

    def test_not_in_enforcement_and_not_active(self):
        data = json.loads(self.a.paths.knowledge.read_text())["items"]
        self.assertNotIn(self.x, [i["id"] for i in domain.active(data)])
        act = enforce.action("Bash", {"command": "scripts/release.sh rc1"}, None, self.root)
        self.assertEqual(enforce.violations(data, act, self.root), [])
        self.assertNotIn(self.x, "".join(projector.render(data).values()))

    def test_kept_through_session_start_and_resumes_after_confirmation(self):
        hooks.session_start(self.a, {"session_id": "s2", "source": "startup"})
        self.assertEqual(item(self.a, self.x)["status"], "active")  # waiting, not retired
        self.assertIn(f"{self.x} waits for {self.p}", self.a.status())
        self.assertEqual(self.a.confirm(self.p)["result"], "confirmed")
        text = rule_text(self.a)
        self.assertIn(self.p, text)
        self.assertIn(f"Exception in `scripts/**`: Dry runs are fine", text)
        self.assertIn(self.x, [i["id"] for i in self.a.deliver_for_command("scripts/release.sh --dry-run rc1")])


if __name__ == "__main__":
    unittest.main()
