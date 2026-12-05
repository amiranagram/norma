import json
import tempfile
import unittest
from pathlib import Path

from precedent import enforce, hooks
from precedent.secrets import SecretGuard
from precedent.service import Precedent

STAMP = {"kind": "constraint", "speaker": "user", "statement": "Never run scripts/stamp.sh directly; stamp with make stamp.",
         "rationale": "make stamp runs the release checks first.",
         "scope": {"commands": ["scripts/stamp.sh"]},
         "guard": {"commands": ["scripts/stamp.sh"], "alternative": "make stamp NOTE=<note>"}}
APPROVED = {"kind": "constraint", "speaker": "user", "statement": "Never change ops/approved.txt by hand; use make approve.",
            "rationale": None, "guard": {"paths": ["ops/approved.txt"], "alternative": "make approve VERSION=<version>"}}
LESSON = {"kind": "procedure", "speaker": "observed",  # the M4 billing lesson, given a guard it must never use
          "statement": "Run billing tests from the repo root with: node --test packages/billing/test/*.test.js (not npm test inside packages/billing)",
          "rationale": None, "scope": {"paths": ["packages/billing/**"]}, "guard": {"commands": ["npm test"]}}


def project():
    root = Path(tempfile.mkdtemp())
    for d in ("ops", "scripts", "packages/billing"):
        (root / d).mkdir(parents=True)
    (root / "scripts/stamp.sh").write_text("#!/bin/sh\n")
    (root / "ops/approved.txt").write_text("1.3.0\n")
    return root


class Guards(unittest.TestCase):
    def setUp(self):
        self.root = project()
        self.sid = 0

    def app(self, sid=None):
        return Precedent(self.root, guard=SecretGuard(self.root, environ={}), session_id=sid or "s1")

    def rec(self, record, **extra):
        out = self.app().record(json.dumps(dict(record, **extra)))
        self.assertEqual(out["result"], "recorded", out)
        return out["item"]

    def pre(self, tool, tool_input, pid="p1", tuid=None, sid="s1"):
        self.sid += 1
        out = hooks.pre_tool_use(self.app(sid), {"tool_name": tool, "tool_input": tool_input, "cwd": str(self.root),
                                                 "prompt_id": pid, "tool_use_id": tuid or f"toolu_{self.sid}"})
        spec = (out or {}).get("hookSpecificOutput") or {}
        if spec.get("permissionDecision") == "deny":
            return "deny", spec["permissionDecisionReason"]
        if "[precedent guard]" in (spec.get("additionalContext") or ""):
            return "remind", spec["additionalContext"]
        # "context": knowledge added without holding the call (it runs); None: nothing to say (it runs)
        return (spec.get("permissionDecision") or "context" if spec else None), spec.get("additionalContext") or spec.get("permissionDecisionReason", "")

    def bash(self, command, **kw):
        return self.pre("Bash", {"command": command}, **kw)

    def item(self, rid):
        return next(i for i in json.loads((self.root / ".precedent/knowledge.json").read_text())["items"] if i["id"] == rid)

    def count(self, rid):
        p = self.root / ".precedent/local/attempts.json"
        return json.loads(p.read_text()).get(rid, {}).get("count", 0) if p.exists() else 0

    # ---- command rules ------------------------------------------------------------------------
    def test_command_rule_reminds_once_then_blocks_the_second_distinct_attempt(self):
        rid = self.rec(STAMP)
        decision, text = self.bash("sh scripts/stamp.sh rc1", pid="p1", tuid="toolu_A")
        self.assertEqual(decision, "remind")
        self.assertIn("make stamp NOTE=<note>", text)
        self.assertEqual(self.bash("sh scripts/stamp.sh rc1", pid="p1", tuid="toolu_A")[0], "remind")  # duplicate event
        self.assertEqual(self.bash("sh scripts/stamp.sh rc1", pid="p1", tuid="toolu_B")[0], "remind")  # same action, same prompt
        self.assertEqual(self.count(rid), 1)
        decision, reason = self.bash("./scripts/stamp.sh rc2", pid="p2", sid="s2")  # a fresh session
        self.assertEqual(decision, "deny")
        for part in ("Precedent blocked this command", rid, "make stamp runs the release checks first",
                     "Instead: make stamp NOTE=<note>", f"precedent forget {rid}"):
            self.assertIn(part, reason)
        item = self.item(rid)
        self.assertEqual((item["enforcement"], item["rev"]), ("block", 2))
        self.assertIn("escalated to blocking after 2 distinct attempts", item["revisions"][-1]["change"])
        from precedent.projector import line
        self.assertIn("Precedent blocks actions that break it.", line(item))
        self.assertEqual(self.bash("sh scripts/stamp.sh rc3", pid="p3")[0], "deny")
        self.assertEqual(self.count(rid), 2)  # a blocked action never counts again
        self.assertIsNone(self.bash("make stamp NOTE=rc2", pid="p3")[0])  # the alternative runs

    def test_every_way_of_running_the_command_is_caught(self):
        self.rec(STAMP, guard=dict(STAMP["guard"], block=True))
        for command in ("sh scripts/stamp.sh x", "./scripts/stamp.sh x", "bash scripts/stamp.sh x",
                        f"{self.root}/scripts/stamp.sh x", "cd ops && ../scripts/stamp.sh x 2>&1; echo \"exit=$?\"",
                        "bash -c 'scripts/stamp.sh x'", "FOO=1 sh ./scripts/stamp.sh x | tail -1"):
            self.assertEqual(self.bash(command)[0], "deny", command)
        for command in ("make stamp NOTE=x", "cat scripts/stamp.sh", "ls scripts", "sh scripts/stamp-other.sh"):
            self.assertIsNone(self.bash(command)[0], command)

    def test_explicit_block_takes_effect_on_the_first_attempt(self):
        rid = self.rec(STAMP, guard=dict(STAMP["guard"], block=True))
        decision, reason = self.bash("sh scripts/stamp.sh rc1")
        self.assertEqual(decision, "deny")
        self.assertIn("The user asked for it to be blocked.", reason)
        self.assertEqual(self.item(rid)["revisions"][0]["change"], "created, blocking at the user's request")

    def test_command_exception_runs_even_while_blocked(self):
        rid = self.rec(STAMP, guard=dict(STAMP["guard"], block=True))
        self.rec({"kind": "constraint", "speaker": "user", "statement": "Dry runs of scripts/stamp.sh may be run directly.",
                  "rationale": None, "scope": {"commands": ["scripts/stamp.sh --dry-run"]}, "resolution": {"narrows": rid}})
        decision, text = self.bash("sh scripts/stamp.sh --dry-run rc3")
        self.assertEqual(decision, "context")  # runs, with the exception in context
        self.assertIn("Dry runs", text)
        self.assertEqual(self.bash("sh scripts/stamp.sh rc3")[0], "deny")
        self.assertEqual(self.bash("sh scripts/stamp.sh --dry-run x && sh scripts/stamp.sh x")[0], "deny")  # not all covered

    def test_retiring_a_command_rule_lifts_the_block_at_once(self):
        rid = self.rec(STAMP, guard=dict(STAMP["guard"], block=True))
        self.assertEqual(self.bash("sh scripts/stamp.sh rc1")[0], "deny")
        self.assertEqual(self.app().forget(rid)["result"], "retired")
        self.assertIsNone(self.bash("sh scripts/stamp.sh rc1")[0])

    # ---- protected-path rules -----------------------------------------------------------------
    def test_path_rule_reminds_then_blocks_for_bash_and_edit_tools(self):
        rid = self.rec(APPROVED)
        self.assertEqual(self.bash("echo 1.4.0 >> ops/approved.txt", pid="p1")[0], "remind")
        decision, reason = self.pre("Edit", {"file_path": str(self.root / "ops/approved.txt"), "old_string": "a", "new_string": "b"}, pid="p2")
        self.assertEqual(decision, "deny")
        self.assertIn("Precedent blocked this edit", reason)
        for command in ("printf '1.4.0\\n' | tee -a ops/approved.txt", "sed -i 's/1.3/1.4/' ops/approved.txt",
                        "cd ops && echo x > approved.txt", "cp /tmp/x ops/approved.txt", "rm ops/approved.txt"):
            self.assertEqual(self.bash(command, pid="p3")[0], "deny", command)
        for command in ("cat ops/approved.txt", "grep 1.3 ops/approved.txt", "make approve VERSION=1.4.0",
                        "echo x >> ops/notes.txt"):
            self.assertIsNone(self.bash(command, pid="p3")[0], command)
        self.assertEqual(self.count(rid), 2)

    def test_explicit_path_block_and_retirement(self):
        rid = self.rec(APPROVED, guard=dict(APPROVED["guard"], block=True))
        self.assertEqual(self.pre("Write", {"file_path": str(self.root / "ops/approved.txt"), "content": "x"})[0], "deny")
        self.assertEqual(self.bash("echo 1.4.0 >> ops/approved.txt")[0], "deny")
        self.app().end(rid)
        self.assertIsNone(self.bash("echo 1.4.0 >> ops/approved.txt")[0])

    def test_path_exception(self):
        rid = self.rec({"kind": "constraint", "speaker": "user", "statement": "Never change files in ops/ by hand; use make.",
                        "rationale": None, "guard": {"paths": ["ops/**"], "block": True}})
        self.rec({"kind": "constraint", "speaker": "user", "statement": "ops/notes.txt may be edited by hand.", "rationale": None,
                  "scope": {"paths": ["ops/notes.txt"]}, "resolution": {"narrows": rid}})
        self.assertIsNone(self.bash("echo hi >> ops/notes.txt")[0])
        self.assertEqual(self.bash("echo hi >> ops/approved.txt")[0], "deny")

    def test_first_write_delivery_is_not_an_attempt(self):
        rid = self.rec({"kind": "constraint", "speaker": "user", "statement": "Never add files under ops/approved/ by hand; use make approve.",
                        "rationale": None, "scope": {"paths": ["ops/**"]}, "guard": {"paths": ["ops/approved/**"]}})
        write = {"file_path": str(self.root / "ops/approved/1.4.0.txt"), "content": "ok"}
        decision, reason = self.pre("Write", write, pid="p1")
        self.assertEqual(decision, "deny")
        self.assertIn("not in context yet", reason)  # context delivery
        self.assertEqual(self.count(rid), 0)
        self.assertEqual(self.pre("Write", write, pid="p1")[0], "remind")  # the retry is the first attempt
        self.assertEqual(self.count(rid), 1)

    def test_a_guard_only_path_rule_loads_where_it_guards(self):
        from precedent import projector
        self.rec(APPROVED)
        files = list((self.root / ".claude/rules/precedent").glob("*.md"))
        self.assertEqual(len(files), 1)
        self.assertNotEqual(files[0].name, "global.md")
        self.assertIn("ops/approved.txt", files[0].read_text().split("---")[1])  # paths: frontmatter

    def test_an_exception_is_delivered_without_holding_the_command(self):
        rid = self.rec(STAMP)
        self.rec({"kind": "constraint", "speaker": "user", "statement": "Dry runs of scripts/stamp.sh may be run directly.",
                  "rationale": None, "scope": {"commands": ["scripts/stamp.sh --dry-run"]}, "resolution": {"narrows": rid}})
        out = hooks.pre_tool_use(self.app(), {"tool_name": "Bash", "tool_input": {"command": "sh scripts/stamp.sh --dry-run x"},
                                              "cwd": str(self.root), "prompt_id": "p1", "tool_use_id": "t1"})
        self.assertNotIn("permissionDecision", out["hookSpecificOutput"])
        self.assertIn("an exception applies", out["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(self.count(rid), 0)

    def test_messages_name_who_set_the_rule(self):
        self.rec(STAMP, guard=dict(STAMP["guard"], block=True), speaker="named:Sara")
        self.assertIn("a rule Sara set on", self.bash("sh scripts/stamp.sh x")[1])

    # ---- what can never guard -----------------------------------------------------------------
    def test_observed_lesson_stays_advisory_even_after_two_wrong_runs(self):
        rid = self.rec(LESSON)
        for pid in ("p1", "p2", "p3"):
            decision = self.bash("cd packages/billing && npm test", pid=pid, sid=pid)[0]
            self.assertNotEqual(decision, "deny")
            self.assertNotEqual(decision, "remind")
        self.assertEqual(self.count(rid), 0)
        self.assertNotIn("enforcement", {k: v for k, v in self.item(rid).items() if v == "block"})
        out = self.app().record(json.dumps(dict(LESSON, statement="Run billing tests only from the repo root, never npm test in the package.",
                                                guard={"commands": ["npm test"], "block": True})))
        self.assertEqual((out["result"], out["field"]), ("rejected", "guard.block"))

    def test_a_confirmed_lesson_can_be_enforced(self):
        rid = self.rec(LESSON)
        self.assertEqual(self.app().enforce(rid)["result"], "enforced")
        self.assertEqual(self.bash("cd packages/billing && npm test")[0], "deny")
        no_guard = self.rec({"kind": "convention", "speaker": "user", "statement": "Prefer small commits in this repository.", "rationale": None})
        self.assertEqual(self.app().enforce(no_guard)["result"], "rejected")

    def test_needs_review_items_do_not_guard(self):
        rid = self.rec(STAMP, guard=dict(STAMP["guard"], block=True))
        data = json.loads((self.root / ".precedent/knowledge.json").read_text())
        data["items"][0]["status"] = "needs-review"
        (self.root / ".precedent/knowledge.json").write_text(json.dumps(data))
        self.assertNotEqual(self.bash("sh scripts/stamp.sh x")[0], "deny")

    def test_the_attempt_ledger_keeps_no_command_text(self):
        self.rec(STAMP)
        self.bash("sh scripts/stamp.sh very-distinctive-note", pid="p1", tuid="toolu_01XyZ")
        raw = (self.root / ".precedent/local/attempts.json").read_text()
        self.assertNotIn("very-distinctive-note", raw)
        self.assertNotIn("toolu_01XyZ", raw)
        self.assertNotIn("stamp", raw)

    def test_read_only_prompt_enforces_without_counting(self):
        rid = self.rec(STAMP)
        app = Precedent(self.root, guard=SecretGuard(self.root, environ={}), session_id="s1", read_only=True)
        found = app.check_guards("Bash", {"command": "sh scripts/stamp.sh x"}, str(self.root), "p1", "toolu_r")
        self.assertEqual(found["decision"], "remind")
        self.assertEqual(self.count(rid), 0)


class Actions(unittest.TestCase):
    def test_writes_and_commands(self):
        root = project()
        act = enforce.action("Bash", {"command": "cd ops && printf x | tee -a approved.txt notes.txt >/dev/null 2>&1"}, str(root), root)
        self.assertEqual(act["writes"], ["ops/approved.txt", "ops/notes.txt"])
        self.assertEqual(enforce.action("Bash", {"command": "echo x > /tmp/elsewhere"}, str(root), root)["writes"], [])
        self.assertIsNone(enforce.action("Read", {"file_path": "x"}, str(root), root))


if __name__ == "__main__":
    unittest.main()
