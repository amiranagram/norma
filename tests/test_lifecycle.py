import datetime as dt
import json
import subprocess
import unittest
from pathlib import Path

from norma import hooks
from norma.secrets import SecretGuard
from norma.service import Norma

import scratch

DAY = dt.datetime(2026, 12, 6, 10, 0, tzinfo=dt.timezone.utc)


def git(root, *args):
    subprocess.run(["git", "-c", "user.email=t@example.invalid", "-c", "user.name=t", *args], cwd=root,
                   check=True, capture_output=True)


def repo():
    root = scratch.folder()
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
    return Norma(root, guard=SecretGuard(root, environ={}), now=clock or Clock(DAY), session_id="s1")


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
        # A session that never had the rule gets no notice.
        from unittest import mock
        from norma import hooks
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
        # An exception ends with its rule.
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

    def undo_the_rule(self):
        """Undoing the record that added the rule leaves its exception without a rule in force."""
        self.assertEqual(self.a.undo(self.p)["result"], "undone")
        self.assertEqual(item(self.a, self.x)["status"], "active")

    def test_an_exception_without_its_rule_is_inactive_at_once(self):
        self.undo_the_rule()
        from norma import items as domain, projector
        data = json.loads(self.a.paths.knowledge.read_text())["items"]
        self.assertNotIn(self.x, [i["id"] for i in domain.active(data)])
        self.assertNotIn(self.x, "".join(projector.render(data).values()))
        self.assertEqual(self.a.deliver_for_prompt("do a dry run of the release with scripts/release.sh --dry-run"), [])

    def test_session_start_retires_an_exception_without_its_rule(self):
        self.undo_the_rule()
        hooks.session_start(self.a, {"session_id": "s1", "source": "startup"})
        self.assertEqual(item(self.a, self.x)["status"], "retired")
        self.assertIn(self.p, item(self.a, self.x)["status_reason"])
        self.assertNotIn(self.x, rule_text(self.a))
        self.assertIn(self.u, rule_text(self.a))       # an unrelated rule still works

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
        return Norma(self.root, guard=SecretGuard(self.root, environ={}), now=Clock(DAY), session_id=sid)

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



BIN = str(Path(__file__).resolve().parents[1] / "solution" / "bin" / "norma")


class BinarySessions(unittest.TestCase):
    """Sessions driven through the real binary."""

    def cli(self, *args, stdin="", sid="s1"):
        import os, subprocess as sp, sys
        env = dict(os.environ, NORMA_PROJECT_DIR=str(self.root), NORMA_SESSION_ID=sid)
        env.pop("CLAUDE_ENV_FILE", None)
        return sp.run([sys.executable, BIN, *args], input=stdin, capture_output=True, text=True, env=env, timeout=30)

    def record(self, **kw):
        out = json.loads(self.cli("record", stdin=json.dumps(dict({"kind": "constraint", "speaker": "user",
                                                                    "resolution": {"new": True}}, **kw))).stdout)
        self.assertEqual(out["result"], "recorded", out)
        return out["item"]

    def hook(self, event, sid, **data):
        out = self.cli("hook", event, stdin=json.dumps(dict({"session_id": sid, "cwd": str(self.root)}, **data)), sid=sid)
        return json.loads(out.stdout) if out.stdout.strip() else {}

    def run_bash(self, command, sid, n):
        """The PreToolUse decision on a Bash call: 'deny', 'remind' or None (it runs), with the reason shown."""
        spec = self.hook("pre-tool-use", sid, tool_name="Bash", tool_input={"command": command},
                         tool_use_id=f"toolu_{sid}_{n}", prompt_id=f"p{n}").get("hookSpecificOutput") or {}
        text = spec.get("permissionDecisionReason") or spec.get("additionalContext") or ""
        if spec.get("permissionDecision") == "deny":
            return "deny", text
        return ("remind" if "[norma guard]" in text else None), text

    def status(self):
        return self.cli("status").stdout


class FreshSessions(BinarySessions):
    """A rule recorded in one session, git changes made with Norma closed, then the hook decision and the rule
    as shown in a fresh session."""

    # ---- a release freeze while migration and main point to the same commit
    def freeze(self):
        self.root = repo()
        git(self.root, "branch", "migration")  # the same commit as main
        rid = self.record(statement="Do not run scripts/release.sh until the migration branch merges",
                          scope={"commands": ["scripts/release.sh"]},
                          guard={"commands": ["scripts/release.sh"], "block": True},
                          conditions=[{"type": "branch_merged", "branch": "migration"}])
        self.assertEqual(self.run_bash("sh scripts/release.sh", "s1", 1)[0], "deny")
        return rid

    def commit_on(self, branch, name):
        git(self.root, "checkout", "-q", branch)
        (self.root / name).write_text(name + "\n")
        git(self.root, "add", name)  # only the work: the store stays uncommitted, as Norma leaves it
        git(self.root, "commit", "-qm", name)
        git(self.root, "checkout", "-q", "main")

    def test_work_merged_from_migration_while_norma_was_closed_lifts_the_freeze(self):
        rid = self.freeze()
        self.commit_on("migration", "schema.sql")
        git(self.root, "merge", "-q", "--no-ff", "-m", "merge migration", "migration")
        self.assertIn("was merged into main", self.hook("session-start", "s2", source="startup").get("systemMessage", ""))
        self.assertEqual(self.run_bash("sh scripts/release.sh", "s2", 1), (None, ""))
        self.assertIn("Norma: 0 active", self.status())
        self.assertEqual(item(app_for(self.root), rid)["status"], "retired")

    def test_the_freeze_holds_when_neither_branch_changed_or_only_main_advanced(self):
        for advance_main in (False, True):
            with self.subTest(advance_main=advance_main):
                rid = self.freeze()
                if advance_main:
                    self.commit_on("main", "hotfix.txt")
                self.hook("session-start", "s2", source="startup")
                decision, reason = self.run_bash("sh scripts/release.sh", "s2", 1)
                self.assertEqual(decision, "deny")
                self.assertIn(rid, reason)
                self.assertEqual(item(app_for(self.root), rid)["status"], "active")

    # ---- the same freeze after migration is deleted with Norma closed
    UNKNOWN = "Norma can’t verify whether migration was merged into main"

    def deleted_with_norma_closed(self, how):
        rid = self.freeze()
        self.commit_on("migration", "schema.sql")
        if how == "merged":
            git(self.root, "merge", "-q", "--no-ff", "-m", "Merge branch 'migration'", "migration")
        elif how == "unrelated merge":  # another branch merged, with a message that names migration
            git(self.root, "branch", "docs")
            self.commit_on("docs", "notes.md")
            git(self.root, "merge", "-q", "--no-ff", "-m", "Merge branch 'migration'", "docs")
        git(self.root, "branch", "-qD", "migration")
        return rid

    def test_a_deleted_branch_whose_work_no_session_saw_keeps_the_freeze_and_says_it_cannot_tell(self):
        for how in ("merged", "unmerged", "unrelated merge"):
            with self.subTest(how=how):
                rid = self.deleted_with_norma_closed(how)
                start = self.hook("session-start", "s2", source="startup")
                self.assertIn(self.UNKNOWN, start["systemMessage"])
                self.assertIn(f"`norma end {rid}`", start["systemMessage"])
                self.assertNotIn("without being merged", start["systemMessage"])
                self.assertIn(self.UNKNOWN, start["hookSpecificOutput"]["additionalContext"])  # Claude hears it too
                self.assertEqual(self.run_bash("sh scripts/release.sh", "s2", 1)[0], "deny")
                self.assertEqual(item(app_for(self.root), rid)["status"], "active")
                self.assertNotIn("systemMessage", self.hook("session-start", "s3", source="startup"))  # said once

    def test_a_deleted_branch_whose_work_a_session_saw_ends_when_that_work_landed(self):
        for merged in (True, False):
            with self.subTest(merged=merged):
                rid = self.freeze()
                self.commit_on("migration", "schema.sql")
                self.hook("session-start", "s2", source="startup")  # Norma sees migration ahead of main
                if merged:
                    git(self.root, "merge", "-q", "--no-ff", "-m", "merge", "migration")
                git(self.root, "branch", "-qD", "migration")
                start = self.hook("session-start", "s3", source="startup")
                if merged:
                    self.assertIn("was merged into main (and then deleted)", start["systemMessage"])
                    self.assertEqual(self.run_bash("sh scripts/release.sh", "s3", 1), (None, ""))
                    self.assertEqual(item(app_for(self.root), rid)["status"], "retired")
                else:  # the genuinely unmerged deletion: its work is known not to be in main
                    self.assertIn("migration was deleted without being merged into main", start["systemMessage"])
                    self.assertNotIn(self.UNKNOWN, start["systemMessage"])
                    self.assertEqual(self.run_bash("sh scripts/release.sh", "s3", 1)[0], "deny")
                    self.assertEqual(item(app_for(self.root), rid)["status"], "active")

    # ---- a protected script renamed with git mv
    def test_a_protected_script_renamed_with_git_mv_stays_protected_under_its_new_name_only(self):
        for blocks, guard in ((False, {"alternative": "make release"}), (True, {"alternative": "make release", "block": True})):
            with self.subTest(blocks=blocks):
                self.root = repo()
                rid = self.record(statement="Never run ./scripts/release.sh by hand; use make release",
                                  rationale="make release runs the checks first",
                                  scope={"commands": ["./scripts/release.sh"]},
                                  guard=dict(guard, commands=["./scripts/release.sh"]))
                git(self.root, "mv", "scripts/release.sh", "scripts/ship.sh")
                git(self.root, "commit", "-qm", "rename")
                self.hook("session-start", "s2", source="startup")
                self.assertIn("Never run ./scripts/ship.sh by hand", self.status())
                self.assertNotIn("release.sh", self.status())
                # the new name: the original reminder (first breach) or block, naming the new path
                decision, reason = self.run_bash("./scripts/ship.sh", "s2", 1)
                self.assertEqual(decision, "deny" if blocks else "remind")
                self.assertIn(f'({rid}): "Never run ./scripts/ship.sh by hand; use make release"', reason)
                self.assertIn("Instead: make release", reason)
                # the old name, in another fresh session: no guard, no injected rule
                self.hook("session-start", "s3", source="startup")
                self.assertEqual(self.run_bash("./scripts/release.sh", "s3", 1), (None, ""))
                self.assertEqual(self.run_bash("sh scripts/release.sh", "s3", 2), (None, ""))
                stored = item(app_for(self.root), rid)
                self.assertEqual((stored["guard"]["commands"], stored["scope"]["commands"]),
                                 (["./scripts/ship.sh"], ["./scripts/ship.sh"]))


class ClonedRepositories(BinarySessions):
    """Real clones of an upstream fixture, through the real binary. The fixture fetches; Norma only reads
    what is already local."""

    FREEZE = "Do not run scripts/release.sh until the migration branch merges"

    def upstream(self, default="main"):
        up = repo()
        if default != "main":
            git(up, "branch", "-qm", "main", default)
        git(up, "branch", "migration")
        git(up, "checkout", "-q", "migration")
        (up / "schema.sql").write_text("create table t (id int);\n")
        git(up, "add", "schema.sql")
        git(up, "commit", "-qm", "migration work")
        git(up, "checkout", "-q", default)
        return up

    def clone(self, up, *args):
        self.root = scratch.folder() / "consumer"
        git(up.parent, "clone", "-q", *args, str(up), str(self.root))
        return self.root

    def record_freeze(self, **condition):
        return self.record(statement=self.FREEZE, scope={"commands": ["scripts/release.sh"]},
                           guard={"commands": ["scripts/release.sh"], "block": True},
                           conditions=[dict({"type": "branch_merged", "branch": "migration"}, **condition)])

    def test_an_ordinary_clone_infers_the_default_branch_from_origin_head(self):
        for default in ("main", "stable"):
            with self.subTest(default=default):
                up = self.upstream(default)
                self.clone(up)
                self.assertEqual(subprocess.run(["git", "symbolic-ref", "--short", "refs/remotes/origin/HEAD"],
                                                cwd=self.root, capture_output=True, text=True).stdout.strip(),
                                 f"origin/{default}")
                rid = self.record_freeze()
                cond = item(app_for(self.root), rid)["conditions"][0]
                self.assertEqual(cond["into"], default)
                self.assertTrue(cond["seen_unmerged"])
                self.assertEqual(self.run_bash("sh scripts/release.sh", "s1", 1)[0], "deny")

    def test_a_feature_branch_clone_retires_the_freeze_only_after_fetching_the_merge(self):
        up = self.upstream()
        self.clone(up, "--branch", "migration", "--single-branch")
        git(self.root, "config", "remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*")
        git(self.root, "fetch", "-q", "origin")
        branches = subprocess.run(["git", "branch", "--format=%(refname:short)"], cwd=self.root,
                                  capture_output=True, text=True).stdout.split()
        self.assertEqual(branches, ["migration"])  # main exists only as origin/main
        rid = self.record_freeze(into="main")
        self.assertEqual(item(app_for(self.root), rid)["conditions"][0]["into"], "main")

        self.hook("session-start", "s2", source="startup")  # migration is ahead of main: the freeze holds
        self.assertEqual(self.run_bash("sh scripts/release.sh", "s2", 1)[0], "deny")

        git(up, "merge", "-q", "--no-ff", "-m", "merge migration", "migration")  # upstream only
        self.hook("session-start", "s3", source="startup")
        self.assertEqual(self.run_bash("sh scripts/release.sh", "s3", 1)[0], "deny")
        self.assertEqual(item(app_for(self.root), rid)["status"], "active")

        git(self.root, "fetch", "-q", "origin")
        start = self.hook("session-start", "s4", source="startup")
        self.assertIn("was merged into main", start.get("systemMessage", ""))
        self.assertEqual(self.run_bash("sh scripts/release.sh", "s4", 1), (None, ""))
        self.assertEqual(item(app_for(self.root), rid)["status"], "retired")

    def test_an_explicit_target_is_kept_over_the_default(self):
        up = self.upstream()
        git(up, "branch", "release", "main")
        self.clone(up)  # release exists here only as origin/release
        rid = self.record_freeze(into="release")
        cond = item(app_for(self.root), rid)["conditions"][0]
        self.assertEqual((cond["into"], cond["seen_unmerged"]), ("release", True))
        out = json.loads(self.cli("record", stdin=json.dumps({
            "kind": "constraint", "speaker": "user", "resolution": {"new": True}, "statement": "Do not edit src/invoice.js",
            "conditions": [{"type": "branch_merged", "branch": "migration", "into": "nope"}]})).stdout)
        self.assertEqual(out["result"], "rejected")

    def test_a_repository_without_a_remote_still_infers_a_local_default(self):
        self.root = repo()
        git(self.root, "branch", "migration")
        rid = self.record_freeze()
        self.assertEqual(item(app_for(self.root), rid)["conditions"][0]["into"], "main")

if __name__ == "__main__":
    unittest.main()
