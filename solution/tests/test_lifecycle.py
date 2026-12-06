import datetime as dt
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from precedent import hooks
from precedent.secrets import SecretGuard
from precedent.service import Precedent

DAY = dt.datetime(2026, 12, 6, 10, 0, tzinfo=dt.timezone.utc)


def git(root, *args):
    subprocess.run(["git", "-c", "user.email=t@example.invalid", "-c", "user.name=t", *args], cwd=root,
                   check=True, capture_output=True)


def repo():
    root = Path(tempfile.mkdtemp())
    git(root, "init", "-q", "-b", "main")
    (root / "scripts").mkdir()
    (root / "scripts" / "release.sh").write_text("#!/bin/sh\nset -e\n" + "".join(f"echo step {n}\n" for n in range(8)))
    (root / "src").mkdir()
    (root / "src" / "invoice.js").write_text("export const invoice = 1;\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "init")
    return root


class Clock:
    def __init__(self, now):
        self.value = now

    def __call__(self):
        return self.value


def app_for(root, clock=None):
    return Precedent(root, guard=SecretGuard(root, environ={}), now=clock or Clock(DAY), session_id="s1")


def rec(app, **kw):
    return app.record(json.dumps(dict({"kind": "constraint", "speaker": "user", "resolution": {"new": True}}, **kw)))


def item(app, item_id):
    return [i for i in json.loads(app.paths.knowledge.read_text())["items"] if i["id"] == item_id][0]


def rule_text(app):
    return "".join(p.read_text() for p in app.paths.rules.glob("*.md")) if app.paths.rules.is_dir() else ""


class DateExpiry(unittest.TestCase):
    def setUp(self):
        self.root = repo()
        self.clock = Clock(DAY)
        self.a = app_for(self.root, self.clock)

    def test_rule_ends_after_its_last_day_and_says_so_once(self):
        r = rec(self.a, statement="Do not edit CHANGELOG.md during the code freeze",
                conditions=[{"type": "until_date", "date": "2026-12-07"}])
        self.assertEqual(r["result"], "recorded")
        self.clock.value = DAY + dt.timedelta(days=1)  # the last day itself: still applies
        self.assertEqual(self.a.check_lifecycle(), [])
        self.clock.value = DAY + dt.timedelta(days=2)
        events = self.a.check_lifecycle()
        self.assertEqual([(e["item"], e["event"]) for e in events], [(r["item"], "ended")])
        self.assertIn("2026-12-07", events[0]["reason"])
        stored = item(self.a, r["item"])
        self.assertEqual(stored["status"], "retired")
        self.assertIn("2026-12-07", stored["status_reason"])
        self.assertNotIn("code freeze", rule_text(self.a))
        self.assertEqual(self.a.check_lifecycle(), [])  # once

    def test_session_start_tells_the_person_not_claude_a_rule_ended(self):
        # The agreed design (restored in M6.1): a session that never had the rule gets no unsolicited notice.
        from unittest import mock
        from precedent import hooks
        r = rec(self.a, statement="Do not edit CHANGELOG.md during the code freeze",
                conditions=[{"type": "until_date", "date": "2026-12-07"}])
        self.clock.value = DAY + dt.timedelta(days=2)
        with mock.patch.dict("os.environ", {}, clear=False):
            out = hooks.session_start(self.a, {"source": "startup"})
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertNotIn(r["item"], ctx)
        self.assertNotIn("no longer applies", ctx)
        self.assertIn(r["item"], out["systemMessage"])  # the person is told
        again = hooks.session_start(self.a, {"source": "startup"})["hookSpecificOutput"]["additionalContext"]
        self.assertNotIn(r["item"], again)  # told once

    def test_a_date_already_past_is_rejected_at_record_time(self):
        r = rec(self.a, statement="Do not edit CHANGELOG.md", conditions=[{"type": "until_date", "date": "2026-12-01"}])
        self.assertEqual(r["result"], "rejected")

    def test_undo_cannot_revive_a_rule_whose_end_condition_still_holds(self):
        r = rec(self.a, statement="Do not edit CHANGELOG.md during the code freeze",
                conditions=[{"type": "until_date", "date": "2026-12-06"}])
        self.clock.value = DAY + dt.timedelta(days=1)
        self.a.check_lifecycle()
        out = self.a.undo(r["item"])
        self.assertEqual(out["result"], "rejected")
        self.assertIn("2026-12-06", out["reason"])
        self.assertEqual(item(self.a, r["item"])["status"], "retired")
        self.assertNotIn("code freeze", rule_text(self.a))

    def test_undo_of_forget_still_restores(self):
        r = rec(self.a, statement="Do not edit CHANGELOG.md during the code freeze",
                conditions=[{"type": "until_date", "date": "2026-12-09"}])
        self.a.forget(r["item"])
        self.assertEqual(self.a.undo(r["item"])["result"], "undone")
        self.assertEqual(item(self.a, r["item"])["status"], "active")


class BranchMerge(unittest.TestCase):
    def setUp(self):
        self.root = repo()
        git(self.root, "checkout", "-qb", "billing-rewrite")
        (self.root / "src" / "invoice.js").write_text("export const invoice = 2;\n")
        git(self.root, "commit", "-qam", "rewrite")
        git(self.root, "checkout", "-q", "main")
        self.a = app_for(self.root)
        self.r = rec(self.a, statement="Do not edit src/invoice.js until the billing rewrite lands",
                     scope={"paths": ["src/**"]}, conditions=[{"type": "branch_merged", "branch": "billing-rewrite"}])

    def test_merge_ends_the_rule(self):
        self.assertEqual(self.r["result"], "recorded")
        self.assertIn("Applies until branch billing-rewrite is merged into main.", rule_text(self.a))
        self.assertEqual(self.a.check_lifecycle(), [])
        git(self.root, "merge", "-q", "--no-ff", "-m", "merge", "billing-rewrite")
        events = self.a.check_lifecycle()
        self.assertEqual([e["event"] for e in events], ["ended"])
        self.assertIn("merged into main", events[0]["reason"])
        self.assertEqual(item(self.a, self.r["item"])["status"], "retired")

    def test_an_exception_ends_with_its_rule(self):
        # M6.1 variation (V7): after the merge, the exception "src/legacy/ is exempt" stayed active alone and
        # kept being delivered, still naming the ended rule's wrapper.
        x = rec(self.a, statement="src/legacy/ files may still be edited", scope={"paths": ["src/legacy/**"]},
                resolution={"narrows": self.r["item"]})
        git(self.root, "merge", "-q", "--no-ff", "-m", "merge", "billing-rewrite")
        self.a.check_lifecycle()
        child = item(self.a, x["item"])
        self.assertEqual(child["status"], "retired")
        self.assertIn(self.r["item"], child["status_reason"])

    def test_merge_then_branch_deletion_still_ends_it(self):
        self.a.check_lifecycle()
        git(self.root, "merge", "-q", "--no-ff", "-m", "merge", "billing-rewrite")
        git(self.root, "branch", "-qd", "billing-rewrite")
        self.assertEqual([e["event"] for e in self.a.check_lifecycle()], ["ended"])

    def test_deleting_an_unmerged_branch_does_not_end_it(self):
        git(self.root, "branch", "-qD", "billing-rewrite")
        events = self.a.check_lifecycle()
        self.assertEqual([e["event"] for e in events], ["note"])
        self.assertIn("deleted without being merged", events[0]["reason"])
        self.assertEqual(item(self.a, self.r["item"])["status"], "active")
        self.assertIn("billing rewrite lands", rule_text(self.a))
        self.assertEqual(self.a.check_lifecycle(), [])  # the note is given once

    def test_option_like_values_never_reach_git(self):
        r = rec(self.a, statement="Do not touch payments", conditions=[{"type": "branch_merged", "branch": "--output=x"}])
        self.assertEqual(r["result"], "rejected")
        data = json.loads(self.a.paths.knowledge.read_text())  # a tampered committed store
        data["items"][0]["conditions"][0].update(branch="--output=/tmp/x", tip="--help", into="-x")
        self.a.paths.knowledge.write_text(json.dumps(data))
        self.a.check_lifecycle()  # must not raise or run git with those as options
        self.assertFalse(Path("/tmp/x").exists())

    def test_unknown_branch_is_rejected_at_record_time(self):
        r = rec(self.a, statement="Do not touch the payments module", conditions=[{"type": "branch_merged", "branch": "nope"}])
        self.assertEqual(r["result"], "rejected")
        self.assertIn("nope", r["reason"])


class StaleReferences(unittest.TestCase):
    def setUp(self):
        self.root = repo()
        self.a = app_for(self.root)
        self.r = rec(self.a, kind="procedure", statement="Cut releases with scripts/release.sh, never by hand")

    def test_targets_named_in_the_statement_are_watched(self):
        self.assertEqual([w["path"] for w in item(self.a, self.r["item"])["watch"]], ["scripts/release.sh"])

    def test_committed_rename_updates_the_reference(self):
        git(self.root, "mv", "scripts/release.sh", "scripts/publish.sh")
        (self.root / "scripts" / "publish.sh").write_text((self.root / "scripts" / "publish.sh").read_text() + "echo done\n")
        git(self.root, "commit", "-qam", "rename")
        events = self.a.check_lifecycle()
        self.assertEqual([e["event"] for e in events], ["updated"])
        stored = item(self.a, self.r["item"])
        self.assertEqual(stored["statement"], "Cut releases with scripts/publish.sh, never by hand")
        self.assertEqual(stored["status"], "active")
        self.assertIn("scripts/publish.sh", rule_text(self.a))
        self.assertNotIn("scripts/release.sh", rule_text(self.a))
        self.assertEqual(self.a.check_lifecycle(), [])

    def test_plain_move_without_git_is_found_by_content(self):
        (self.root / "scripts" / "release.sh").rename(self.root / "scripts" / "ship.sh")
        self.assertEqual([e["event"] for e in self.a.check_lifecycle()], ["updated"])
        self.assertIn("scripts/ship.sh", item(self.a, self.r["item"])["statement"])

    def test_ambiguous_move_needs_review(self):
        body = (self.root / "scripts" / "release.sh").read_text()
        (self.root / "scripts" / "release.sh").unlink()
        (self.root / "scripts" / "release-web.sh").write_text(body)
        (self.root / "scripts" / "release-api.sh").write_text(body)
        events = self.a.check_lifecycle()
        self.assertEqual([e["event"] for e in events], ["review"])
        self.assertIn("release-api.sh", events[0]["reason"])
        stored = item(self.a, self.r["item"])
        self.assertEqual(stored["status"], "needs-review")
        self.assertIn("scripts/release.sh", stored["statement"])  # never guessed
        self.assertNotIn("Cut releases", rule_text(self.a))  # not applied while uncertain
        self.assertEqual(self.a.confirm(self.r["item"])["result"], "confirmed")
        self.assertIn("Cut releases", rule_text(self.a))

    def test_deleted_target_needs_review(self):
        (self.root / "scripts" / "release.sh").unlink()
        self.assertEqual([e["event"] for e in self.a.check_lifecycle()], ["review"])

    def test_rule_forbidding_a_file_stays_while_it_is_absent(self):
        r = rec(self.a, statement="Never create src/config.local.js; use .env.local instead")
        self.assertEqual(item(self.a, r["item"]).get("watch", []), [])
        self.assertEqual(self.a.check_lifecycle(), [])
        self.assertEqual(item(self.a, r["item"])["status"], "active")


class PathConditions(unittest.TestCase):
    def test_path_appearing_or_disappearing_ends_the_rule(self):
        root = repo()
        a = app_for(root)
        r1 = rec(a, statement="Call the old API client until src/api-v2/ exists",
                 conditions=[{"type": "path_exists", "path": "src/api-v2/**"}])
        r2 = rec(a, statement="Keep src/invoice.js in sync with the legacy schema while it exists",
                 conditions=[{"type": "path_absent", "path": "src/invoice.js"}])
        self.assertEqual(a.check_lifecycle(), [])
        (root / "src" / "api-v2").mkdir()
        (root / "src" / "api-v2" / "client.js").write_text("x\n")
        (root / "src" / "invoice.js").unlink()
        ended = {e["item"] for e in a.check_lifecycle() if e["event"] == "ended"}
        self.assertEqual(ended, {r1["item"], r2["item"]})


class StatedEnd(unittest.TestCase):
    def test_user_can_end_a_rule(self):
        a = app_for(repo())
        r = rec(a, statement="Do not deploy on Fridays during the migration",
                conditions=[{"type": "stated", "description": "the migration is over"}])
        self.assertEqual(a.end(r["item"])["result"], "ended")
        self.assertEqual(item(a, r["item"])["status"], "retired")

    def test_ending_a_rule_ends_its_exceptions_and_undo_restores_both(self):
        a = app_for(repo())
        r = rec(a, statement="Do not deploy on Fridays during the migration", scope={"paths": ["deploy/**"]},
                conditions=[{"type": "stated", "description": "the migration is over"}])
        x = rec(a, statement="Hotfixes in deploy/hotfix/ may deploy on Fridays", scope={"paths": ["deploy/hotfix/**"]},
                resolution={"narrows": r["item"]})
        a.end(r["item"])
        self.assertEqual(item(a, x["item"])["status"], "retired")
        self.assertEqual(a.undo()["result"], "undone")
        self.assertEqual(item(a, r["item"])["status"], "active")
        self.assertEqual(item(a, x["item"])["status"], "active")


class ForgottenParent(unittest.TestCase):
    """An exception must not outlive a forgotten rule: not in rule files, recall or enforcement."""
    def setUp(self):
        self.root = repo()
        self.a = app_for(self.root)
        self.p = rec(self.a, statement="Never run scripts/release.sh directly; use make release.",
                     scope={"commands": ["scripts/release.sh"], "paths": ["scripts/**"]})["item"]
        self.x = rec(self.a, statement="Dry runs of the release are fine: scripts/release.sh --dry-run may run directly.",
                     scope={"commands": ["scripts/release.sh --dry-run"], "paths": ["scripts/**"]},
                     resolution={"narrows": self.p})["item"]
        self.u = rec(self.a, statement="Invoices in src/ use integer cents.", scope={"paths": ["src/**"]})["item"]

    def test_forget_retires_the_exceptions_at_once_and_undo_restores_both(self):
        self.a.forget(self.p)
        self.assertEqual(item(self.a, self.x)["status"], "retired")
        self.assertIn(self.p, item(self.a, self.x)["status_reason"])
        self.assertNotIn(self.x, rule_text(self.a))
        self.assertIn(self.u, rule_text(self.a))
        self.assertEqual(self.a.undo()["result"], "undone")
        self.assertEqual(item(self.a, self.p)["status"], "active")
        self.assertEqual(item(self.a, self.x)["status"], "active")
        self.assertIn(self.x, rule_text(self.a))

    def orphan_store(self):
        """A store written before the cascade: the parent forgotten, its exception still active."""
        data = json.loads(self.a.paths.knowledge.read_text())
        for i in data["items"]:
            if i["id"] == self.p:
                i["status"], i["status_reason"] = "retired", "forgotten at the user's request"
        self.a.paths.knowledge.write_text(json.dumps(data))
        with open(self.a.paths.undo, "a") as f:
            f.write(json.dumps({"op": 99, "date": "2026-12-06", "added": None, "retired": [self.p], "md": None}) + "\n")

    def test_an_existing_orphan_is_inactive_before_any_repair(self):
        self.orphan_store()
        from precedent import enforce, items as domain, projector
        data = json.loads(self.a.paths.knowledge.read_text())["items"]
        self.assertNotIn(self.x, [i["id"] for i in domain.active(data)])
        self.assertNotIn(self.x, "".join(projector.render(data).values()))
        self.assertEqual(self.a.deliver_for_prompt("do a dry run of the release with scripts/release.sh --dry-run"), [])

    def test_session_start_retires_an_existing_orphan_and_undo_of_the_forget_restores_it(self):
        self.orphan_store()
        hooks.session_start(self.a, {"session_id": "s1", "source": "startup"})
        self.assertEqual(item(self.a, self.x)["status"], "retired")
        self.assertNotIn(self.x, rule_text(self.a))
        self.assertIn(self.u, rule_text(self.a))       # an unrelated rule still works
        self.assertEqual(self.a.undo(self.p)["result"], "undone")
        self.assertEqual(item(self.a, self.p)["status"], "active")
        self.assertEqual(item(self.a, self.x)["status"], "active")


class Hooks(unittest.TestCase):
    """Each session is corrected about the rules it had in context, once; others are not bothered."""

    def setUp(self):
        self.root = repo()
        git(self.root, "checkout", "-qb", "billing-rewrite")
        (self.root / "src" / "invoice.js").write_text("export const invoice = 2;\n")
        git(self.root, "commit", "-qam", "rewrite")
        git(self.root, "checkout", "-q", "main")
        self.a = app_for(self.root)
        self.r = rec(self.a, statement="Do not edit src/invoice.js until the billing rewrite lands",
                     scope={"paths": ["src/**"]}, conditions=[{"type": "branch_merged", "branch": "billing-rewrite"}])
        self.rule_file = str(next(self.a.paths.rules.glob("*.md")))

    def session(self, sid):
        return Precedent(self.root, guard=SecretGuard(self.root, environ={}), now=Clock(DAY), session_id=sid)

    def ctx(self, out):
        return ((out or {}).get("hookSpecificOutput") or {}).get("additionalContext") or ""

    def merge(self):
        git(self.root, "merge", "-q", "--no-ff", "-m", "merge", "billing-rewrite")

    def test_session_that_loaded_the_rule_is_corrected_once_after_another_session_retired_it(self):
        a = self.session("A")
        hooks.instructions_loaded(a, {"file_path": self.rule_file})
        self.assertEqual(self.ctx(hooks.user_prompt_submit(a, {"prompt": "edit invoice.js", "prompt_id": "p1"})), "")
        self.merge()
        b = self.session("B")  # B starts later and is the one that retires the rule
        out_b = hooks.session_start(b, {"session_id": "B", "source": "startup"})
        self.assertNotIn("no longer applies", self.ctx(out_b))  # B never had it in context
        self.assertIn(self.r["item"], out_b.get("systemMessage", ""))  # the person is told
        first = self.ctx(hooks.user_prompt_submit(a, {"prompt": "try again", "prompt_id": "p2"}))
        self.assertIn(self.r["item"], first)
        self.assertIn("no longer applies", first)
        self.assertEqual(self.ctx(hooks.user_prompt_submit(a, {"prompt": "and again", "prompt_id": "p3"})), "")

    def test_session_that_never_saw_the_rule_gets_nothing(self):
        self.merge()
        c = self.session("C")
        self.assertNotIn("no longer applies", self.ctx(hooks.session_start(c, {"session_id": "C", "source": "startup"})))
        self.assertEqual(self.ctx(hooks.user_prompt_submit(c, {"prompt": "edit invoice.js", "prompt_id": "p1"})), "")

    def test_session_that_retires_it_itself_is_corrected_once(self):
        a = self.session("A")
        hooks.instructions_loaded(a, {"file_path": self.rule_file})
        self.merge()
        first = self.ctx(hooks.user_prompt_submit(a, {"prompt": "try again", "prompt_id": "p2"}))
        self.assertEqual(first.count("no longer applies"), 1)
        self.assertEqual(self.ctx(hooks.user_prompt_submit(a, {"prompt": "x", "prompt_id": "p3"})), "")

    def test_git_command_in_the_session_triggers_the_correction(self):
        a = self.session("A")
        hooks.instructions_loaded(a, {"file_path": self.rule_file})
        self.merge()
        out = hooks.post_tool_use(a, {"tool_name": "Bash", "tool_input": {"command": "git merge billing-rewrite"},
                                      "tool_response": {"stdout": ""}})
        self.assertIn("no longer applies", self.ctx(out))

    def test_revised_rule_is_corrected_with_its_new_text(self):
        r = rec(self.a, kind="procedure", statement="Cut releases with scripts/release.sh")
        a = self.session("A")
        for f in self.a.paths.rules.glob("*.md"):
            hooks.instructions_loaded(a, {"file_path": str(f)})
        git(self.root, "mv", "scripts/release.sh", "scripts/publish.sh")
        git(self.root, "commit", "-qm", "rename")
        out = self.ctx(hooks.post_tool_use(a, {"tool_name": "Bash", "tool_input": {"command": "git mv a b"},
                                               "tool_response": {"stdout": ""}}))
        self.assertIn(r["item"], out)
        self.assertIn("scripts/publish.sh", out)


if __name__ == "__main__":
    unittest.main()
