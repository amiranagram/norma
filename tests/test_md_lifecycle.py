"""Lifecycle changes to rules that live in a CLAUDE.md line keep the store and the file in step: lines that expire
together all go, a renamed script is renamed in its line, and a rule awaiting review leaves the file until confirmed.
Each edit goes through the journal, so edits to one file compose, an interrupted run is finished by the next session,
and a line a person edited is kept and reported."""
import json
import unittest

from norma import hooks, instructions
from norma.secrets import SecretGuard
from norma.service import Norma

from test_lifecycle import DAY, Clock, git
from test_md_repair import interrupted_on_claude_md
import scratch

CLAUDE_MD = """# demo

- Use pnpm for all package scripts; never npm or yarn.
- Write commit messages in the imperative mood.
- Deploy with the scripts/deploy.sh wrapper, never by hand.
- Seed the database with the scripts/seed.sh helper only.
- A line a person wrote that Norma never touches.
"""
HUMAN = "- A line a person wrote that Norma never touches."


def project():
    root = scratch.folder()
    git(root, "init", "-q", "-b", "main")
    (root / "scripts").mkdir()
    (root / "scripts" / "deploy.sh").write_text("#!/bin/sh\necho deploy\n")
    (root / "scripts" / "seed.sh").write_text("#!/bin/sh\necho seed\n")
    (root / "CLAUDE.md").write_text(CLAUDE_MD)
    git(root, "add", "-A")
    git(root, "commit", "-qm", "init")
    return root


def app_for(root, sid="setup"):
    return Norma(root, guard=SecretGuard(root, environ={}), now=Clock(DAY), session_id=sid)


def supersede(app, words, statement, **kw):
    ref = [l["id"] for l in instructions.candidate_lines(app.root) if words in l["statement"]][0]
    out = app.record(json.dumps(dict({"kind": "decision", "speaker": "user", "statement": statement,
                                      "resolution": {"supersedes": [ref]}}, **kw)))
    assert out["result"] == "recorded", out
    return out["item"]


def stored(app, item_id):
    return [i for i in json.loads(app.paths.knowledge.read_text())["items"] if i["id"] == item_id][0]


def rule_text(app):
    return "".join(p.read_text() for p in app.paths.rules.glob("*.md")) if app.paths.rules.is_dir() else ""


def start(root, sid):
    out = hooks.session_start(app_for(root, sid), {"session_id": sid, "source": "startup"})
    return out.get("systemMessage", ""), out["hookSpecificOutput"]["additionalContext"]


class Rules(unittest.TestCase):
    def setUp(self):
        self.root = project()
        self.md = self.root / "CLAUDE.md"
        a = app_for(self.root)
        self.a = a
        trial = [{"type": "path_exists", "path": "TRIAL_OVER"}]
        self.bun = supersede(a, "pnpm", "Use bun for all package scripts during the trial", conditions=trial)
        self.cc = supersede(a, "imperative", "Write commit messages as conventional commits during the trial",
                            conditions=trial)
        self.deploy = supersede(a, "deploy.sh", "Deploy only with scripts/deploy.sh, after the tests pass")
        self.seed = supersede(a, "seed.sh", "Seed the database only with scripts/seed.sh, never raw SQL")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "rules")

    def line(self, item_id):
        return instructions.managed_line_for(self.md.read_text(), item_id)

    def assert_settled_across_sessions(self):
        """A second fresh session changes nothing and says nothing more."""
        text, store = self.md.read_text(), self.a.paths.knowledge.read_text()
        message, _ = start(self.root, "s9")
        self.assertEqual((self.md.read_text(), self.a.paths.knowledge.read_text()), (text, store))
        self.assertNotIn("Norma: rule", message)

    # ---- two lines in one file expiring together
    def test_two_lines_that_expire_together_both_leave_the_file(self):
        (self.root / "TRIAL_OVER").write_text("")
        message, _ = start(self.root, "s1")
        text = self.md.read_text()
        self.assertIsNone(self.line(self.bun))
        self.assertIsNone(self.line(self.cc))
        self.assertEqual(stored(self.a, self.bun)["status"], "retired")
        self.assertEqual(stored(self.a, self.cc)["status"], "retired")
        self.assertIn(HUMAN, text)
        self.assertIn(f"; {self.deploy})_", text)
        self.assertIn(self.bun, message)
        self.assertIn(self.cc, message)
        self.assert_settled_across_sessions()

    def test_undo_puts_back_each_of_the_lines_that_expired_together(self):
        (self.root / "TRIAL_OVER").write_text("")
        start(self.root, "s1")
        (self.root / "TRIAL_OVER").unlink()
        first = self.md.read_text().split("\n")
        b = app_for(self.root, "s1")
        self.assertEqual(b.undo(self.cc)["result"], "undone")
        self.assertEqual(b.undo(self.bun)["result"], "undone")
        lines = self.md.read_text().split("\n")
        self.assertLess(lines.index(self.line(self.bun)), lines.index(self.line(self.deploy)))
        self.assertLess(lines.index(self.line(self.cc)), lines.index(self.line(self.deploy)))
        self.assertEqual([l for l in lines if not instructions.is_managed(l)],
                         [l for l in first if not instructions.is_managed(l)])

    # ---- a referenced script renamed with git mv
    def test_a_renamed_script_is_renamed_in_its_line_and_in_the_store(self):
        git(self.root, "mv", "scripts/deploy.sh", "scripts/release.sh")
        message, context = start(self.root, "s1")
        line = self.line(self.deploy)
        self.assertIn("scripts/release.sh", line)
        self.assertNotIn("deploy.sh", self.md.read_text())
        self.assertIn("scripts/release.sh", stored(self.a, self.deploy)["statement"])
        self.assertEqual(stored(self.a, self.deploy)["projection"]["line_hash"], instructions.line_hash(line))
        self.assertNotIn("release.sh", rule_text(self.a))  # delivered from CLAUDE.md only, not twice
        self.assertIn("now refers to scripts/release.sh", message)
        self.assertIn("now refers to scripts/release.sh", context)  # CLAUDE.md may have been read before the change
        self.assert_settled_across_sessions()

    def test_a_rename_is_not_offered_to_undo(self):
        git(self.root, "mv", "scripts/deploy.sh", "scripts/release.sh")
        start(self.root, "s1")
        self.assertEqual(app_for(self.root, "s1").undo()["result"], "rejected")
        self.assertIn("scripts/release.sh", self.line(self.deploy))

    def test_a_line_a_person_edited_is_kept_and_the_conflict_reported_once(self):
        old = self.line(self.deploy)
        edited = old.replace("after the tests pass", "after the tests and lint pass")
        self.md.write_text(self.md.read_text().replace(old, edited))
        git(self.root, "mv", "scripts/deploy.sh", "scripts/release.sh")
        message, _ = start(self.root, "s1")
        self.assertIn(edited, self.md.read_text())
        self.assertIn(f"the line of {self.deploy} was edited by hand", message)
        self.assertIn("scripts/release.sh", stored(self.a, self.deploy)["statement"])
        self.assertNotIn("edited by hand", start(self.root, "s2")[0])

    # ---- a referenced script that disappears: its rule awaits review
    def test_a_rule_awaiting_review_stops_being_an_instruction(self):
        git(self.root, "rm", "-q", "scripts/seed.sh")
        message, context = start(self.root, "s1")
        self.assertEqual(stored(self.a, self.seed)["status"], "needs-review")
        self.assertNotIn("seed.sh", self.md.read_text())
        self.assertNotIn("seed.sh", rule_text(self.a))
        self.assertIn(HUMAN, self.md.read_text())
        self.assertIn(f"rule {self.seed}", context)
        self.assertIn("needs review", message)
        self.assert_settled_across_sessions()

    def test_confirming_puts_the_line_back_in_its_place(self):
        git(self.root, "rm", "-q", "scripts/seed.sh")
        start(self.root, "s1")
        self.assertEqual(app_for(self.root, "s1").confirm(self.seed)["result"], "confirmed")
        lines = self.md.read_text().split("\n")
        self.assertEqual(lines.index(self.line(self.seed)) + 1, lines.index(HUMAN))
        self.assertNotIn("seed.sh", rule_text(self.a))
        self.assertNotIn("held", stored(self.a, self.seed)["projection"])

    def test_confirming_when_its_place_is_gone_delivers_it_from_a_rule_file(self):
        git(self.root, "rm", "-q", "scripts/seed.sh")
        start(self.root, "s1")
        self.md.write_text(self.md.read_text().replace(HUMAN + "\n", ""))
        app_for(self.root, "s1").confirm(self.seed)
        self.assertNotIn("seed.sh", self.md.read_text())
        self.assertIn(f"; {self.seed})_", rule_text(self.a))

    def test_forgetting_a_rule_awaiting_review_keeps_it_out(self):
        git(self.root, "rm", "-q", "scripts/seed.sh")
        start(self.root, "s1")
        self.assertEqual(app_for(self.root, "s1").forget(self.seed)["result"], "retired")
        self.assertNotIn("seed.sh", self.md.read_text() + rule_text(self.a))

    # ---- all of it at once, and interrupted
    def test_every_change_to_one_file_composes(self):
        (self.root / "TRIAL_OVER").write_text("")
        git(self.root, "mv", "scripts/deploy.sh", "scripts/release.sh")
        git(self.root, "rm", "-q", "scripts/seed.sh")
        start(self.root, "s1")
        self.assertEqual(self.md.read_text(), "# demo\n\n" + self.line(self.deploy) + "\n" + HUMAN + "\n")
        self.assertIn("scripts/release.sh", self.line(self.deploy))
        self.assert_settled_across_sessions()

    def test_an_interrupted_update_is_finished_by_the_next_session(self):
        (self.root / "TRIAL_OVER").write_text("")
        git(self.root, "mv", "scripts/deploy.sh", "scripts/release.sh")
        git(self.root, "rm", "-q", "scripts/seed.sh")
        before = self.md.read_text()
        interrupted_on_claude_md(lambda: app_for(self.root, "s1").check_lifecycle())
        self.assertEqual(self.md.read_text(), before)  # the store moved on, the file did not
        self.assertEqual(stored(self.a, self.seed)["status"], "needs-review")
        self.md.write_text(self.md.read_text() + "- Another line a person added meanwhile.\n")
        message, _ = start(self.root, "s2")
        self.assertEqual(self.md.read_text(), "# demo\n\n" + self.line(self.deploy) + "\n" + HUMAN +
                         "\n- Another line a person added meanwhile.\n")
        self.assertIn("scripts/release.sh", self.line(self.deploy))
        self.assertNotIn("could not be made", message)
        self.assert_settled_across_sessions()

    def test_an_interrupted_update_keeps_a_line_a_person_changed_meanwhile(self):
        git(self.root, "rm", "-q", "scripts/seed.sh")
        interrupted_on_claude_md(lambda: app_for(self.root, "s1").check_lifecycle())
        old = self.line(self.seed)
        mine = old.replace("never raw SQL", "never raw SQL in production")
        self.md.write_text(self.md.read_text().replace(old, mine))
        message, _ = start(self.root, "s2")
        self.assertIn(mine, self.md.read_text())
        self.assertIn(f"the line of {self.seed} could not be made", message)
        self.assertNotIn("could not be made", start(self.root, "s3")[0])


if __name__ == "__main__":
    unittest.main()
