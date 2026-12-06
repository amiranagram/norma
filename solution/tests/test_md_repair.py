"""An update interrupted between saving the store and editing CLAUDE.md is finished at the next reconciliation
(M7 consistency pass): the edit is completed when the line is still as expected, recognised when it already
landed, and a line a person changed in the meantime is kept and reported once."""
import json
import unittest

from norma import hooks, service

from test_claude_md import PNPM, pnpm_ref, rec, setup


class Killed(Exception):
    pass


def interrupted_on_claude_md(fn):
    """Run fn with every CLAUDE.md write failing, as if the process died between the store save and the edit."""
    real = service.persist

    def dies(path, text, guard, check=None):
        if path.name == "CLAUDE.md":
            raise Killed()
        return real(path, text, guard, check)
    service.persist = dies
    try:
        return fn()
    except Killed:
        return None
    finally:
        service.persist = real


def items(app):
    return {i["id"]: i for i in json.loads(app.paths.knowledge.read_text())["items"]}


def rule_text(app):
    return "".join(p.read_text() for p in app.paths.rules.glob("*.md")) if app.paths.rules.is_dir() else ""


def bun(app):
    return [k for k, i in items(app).items() if "bun" in i["statement"]][0]


class InterruptedReplacement(unittest.TestCase):
    def setUp(self):
        self.a = setup()
        self.md = self.a.root / "CLAUDE.md"
        interrupted_on_claude_md(lambda: rec(self.a, statement="Use bun for all package scripts",
                                             resolution={"supersedes": [pnpm_ref(self.a)]}))
        self.assertIn(PNPM, self.md.read_text())  # the interruption left the old line in place

    def test_reconcile_finishes_the_edit_once_and_keeps_unrelated_lines(self):
        self.md.write_text(self.md.read_text() + "- A line added by a person afterwards.\n")
        report = self.a.reconcile()
        text = self.md.read_text()
        self.assertNotIn(PNPM, text)
        self.assertIn("- Use bun for all package scripts _(user, ", text)
        self.assertIn("- Components are function components with named exports.", text)
        self.assertIn("- A line added by a person afterwards.", text)
        self.assertIn("<work-log>\n- Use npm here, this block is not ours to touch\n</work-log>", text)
        self.assertNotIn("bun", rule_text(self.a).lower())  # delivered from CLAUDE.md, not twice
        self.assertEqual(report.get("md_conflicts", []), [])
        before = (text, self.a.paths.undo.read_text(), rule_text(self.a))
        self.a.reconcile()
        self.assertEqual((self.md.read_text(), self.a.paths.undo.read_text(), rule_text(self.a)), before)

    def test_undo_still_works_afterwards(self):
        self.a.reconcile()
        self.assertEqual(self.a.undo()["result"], "undone")
        self.assertIn(PNPM, self.md.read_text())
        self.assertNotIn("bun", self.md.read_text().lower())

    def test_undo_without_a_reconciliation_in_between_also_works(self):
        self.assertEqual(self.a.undo()["result"], "undone")
        self.assertIn(PNPM, self.md.read_text())
        self.assertNotIn("bun", self.md.read_text().lower() + rule_text(self.a).lower())

    def test_a_line_changed_by_a_person_is_kept_and_reported_once(self):
        self.md.write_text(self.md.read_text().replace(PNPM, "- Use pnpm 9 for all package scripts."))
        first = self.a.reconcile()
        self.assertIn("- Use pnpm 9 for all package scripts.", self.md.read_text())
        self.assertEqual(len(first["md_conflicts"]), 1)
        self.assertIn("CLAUDE.md", first["md_conflicts"][0])
        self.assertIn("bun", rule_text(self.a).lower())  # the new rule is still delivered, from a rule file
        self.assertEqual(self.a.reconcile().get("md_conflicts", []), [])

    def test_session_start_does_it_and_tells_the_person_about_a_conflict(self):
        self.md.write_text(self.md.read_text().replace(PNPM, "- Use pnpm 9 for all package scripts."))
        out = hooks.session_start(self.a, {"session_id": "s2", "source": "startup"})
        self.assertIn("CLAUDE.md", out["systemMessage"])
        out2 = hooks.session_start(self.a, {"session_id": "s3", "source": "startup"})
        self.assertNotIn("CLAUDE.md", out2.get("systemMessage", ""))


class EditThatAlreadyLanded(unittest.TestCase):
    def test_a_landed_edit_without_its_settled_mark_is_recognised(self):
        a = setup()
        md = a.root / "CLAUDE.md"
        real_append = service.Norma._append_undo

        def no_settle(self, entry):  # dies right after the CLAUDE.md write, before marking it settled
            if "md_settled" in entry:
                raise Killed()
            return real_append(self, entry)
        service.Norma._append_undo = no_settle
        try:
            rec(a, statement="Use bun for all package scripts", resolution={"supersedes": [pnpm_ref(a)]})
        except Killed:
            pass
        finally:
            service.Norma._append_undo = real_append
        text = md.read_text()
        self.assertEqual(a.reconcile().get("md_conflicts", []), [])
        self.assertEqual(md.read_text(), text)
        self.assertIn('"md_settled"', a.paths.undo.read_text())


class InterruptedForget(unittest.TestCase):
    def setUp(self):
        self.a = setup()
        self.md = self.a.root / "CLAUDE.md"
        rec(self.a, statement="Use bun for all package scripts", resolution={"supersedes": [pnpm_ref(self.a)]})
        self.k = bun(self.a)
        interrupted_on_claude_md(lambda: self.a.forget(self.k))
        self.assertEqual(items(self.a)[self.k]["status"], "retired")
        self.assertIn(f"; {self.k})_", self.md.read_text())  # the retired rule's line is still there

    def test_reconcile_removes_the_line_once(self):
        self.a.reconcile()
        text = self.md.read_text()
        self.assertNotIn(f"; {self.k})_", text)
        self.assertIn("- Components are function components with named exports.", text)
        self.a.reconcile()
        self.assertEqual(self.md.read_text(), text)

    def test_undo_of_the_forget_still_restores_the_line(self):
        self.a.reconcile()
        self.assertEqual(self.a.undo(self.k)["result"], "undone")
        self.assertIn(f"; {self.k})_", self.md.read_text())
        self.assertEqual(items(self.a)[self.k]["status"], "active")

    def test_a_person_editing_the_retired_line_keeps_their_edit(self):
        line = [l for l in self.md.read_text().split("\n") if l.endswith(f"; {self.k})_")][0]
        edited = line.replace("Use bun", "Use bun (or pnpm in CI)")
        self.md.write_text(self.md.read_text().replace(line, edited))
        report = self.a.reconcile()
        self.assertIn(edited, self.md.read_text())
        self.assertEqual(len(report["md_conflicts"]), 1)
        self.assertEqual(self.a.reconcile().get("md_conflicts", []), [])


class ReadOnlyDoesNothing(unittest.TestCase):
    def test_a_held_session_does_not_repair(self):
        a = setup()
        interrupted_on_claude_md(lambda: rec(a, statement="Use bun for all package scripts",
                                             resolution={"supersedes": [pnpm_ref(a)]}))
        held = service.Norma(a.root, guard=a.guard, session_id="h", read_only=True)
        undo_before = a.paths.undo.read_text()
        self.assertEqual(held.settle_md_edits(), [])
        self.assertIn(PNPM, (a.root / "CLAUDE.md").read_text())
        self.assertEqual(a.paths.undo.read_text(), undo_before)


if __name__ == "__main__":
    unittest.main()
