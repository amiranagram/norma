import json
import os
import shlex
import subprocess
import sys
import unittest
from pathlib import Path

from norma import cues, hooks
from norma.secrets import SecretGuard
from norma.service import Norma

import scratch

BIN = str(Path(__file__).resolve().parents[1] / "plugins" / "norma" / "bin" / "norma")
REC = {"kind": "decision", "statement": "Use pnpm for package scripts, never npm", "rationale": "CI only has pnpm"}


def app(env=""):
    root = scratch.folder()
    if env:
        (root / ".env").write_text(env)
    return Norma(root, guard=SecretGuard(root, environ={}), session_id="s-test")


class Cues(unittest.TestCase):
    def test_detects_durable_wording(self):
        for text, label in [
            ("From now on we use pnpm in this repo", "decision"),
            ("We decided to keep all dates in UTC", "decision"),
            ("Don't touch the checkout page until the redesign is merged", "temporary"),
            ("No, that's wrong: tests go next to the source file", "correction"),
            ("Remember that staging deploys need a VPN", "remember"),
            ("Never edit files in generated/", "decision"),
            ("We run database migrations with scripts/migrate.sh, never by applying SQL by hand", "decision"),
            ("we deploy the worker through make deploy", "decision"),
            ("Until dashboard-v2 is merged, every endpoint must wrap its payload", "temporary"),
            ("Dana decided that endpoints wrap their payloads", "decision"),
            # a switch of tool
            ("We moved from black to ruff format last week. Format worker.py the new way.", "decision"),
            ("We switched from flake8 to ruff check", "decision"),
            ("Change of plan from Dana: the wrapper key is \"result\", not \"data\".", "decision"),
            ("Lena changed it: partners now read the key records", "decision"),
            ("While you're in app.py: Dana's changed her mind, responses use the key result", "decision"),
            ("Dana has changed the rule: use result", "decision"),
            # an object between the verb and "from"; an exception stated as such
            ("We moved linting from flake8 to ruff check last week.", "decision"),
            ("One exception to Lena's rule: endpoints under services/api/internal/ return bare payloads", "decision"),
            ("Health checks are the exception: they stay unwrapped", "decision"),
        ]:
            with self.subTest(text=text):
                self.assertEqual(cues.detect(text), label)

    def test_ignores_ordinary_requests(self):
        for text in ["Add a lint script to package.json", "Rename foo to bar in utils.ts",
                     "Why does the build fail?", "/norma:status", "loop until the queue is empty",
                     "Run the database migrations.", "Can we deploy this with the new flag?",
                     "Keep retrying until it must stop", "the parser decided to skip the line",
                     "Move the helper from utils.py to core.py", "What changed in the last commit?",
                     "Why does this raise an exception?", "We moved the meeting to Friday"]:
            with self.subTest(text=text):
                self.assertIsNone(cues.detect(text))


class OneOffInstructions(unittest.TestCase):
    """A sentence that only bounds the current request opens no cue, so the turn ends without a reminder; a
    durable rule in the same prompt still opens one. Through the real binary's prompt and stop hooks."""
    ONE_OFF = "Run the billing tests. Do not run anything else."
    DURABLE = "From now on, never run the release script directly"

    def turn(self, prompt, sid):
        root = scratch.folder()
        env = dict(os.environ, NORMA_PROJECT_DIR=str(root))
        env.pop("CLAUDE_ENV_FILE", None)

        def hook(event, **data):
            out = subprocess.run([sys.executable, BIN, "hook", event], capture_output=True, text=True, env=env, timeout=30,
                                 input=json.dumps(dict({"session_id": sid, "cwd": str(root)}, **data))).stdout
            return ((json.loads(out) if out.strip() else {}).get("hookSpecificOutput") or {}).get("additionalContext", "")
        return hook("user-prompt-submit", prompt=prompt, prompt_id="p1"), hook("stop")

    def test_a_one_off_instruction_opens_no_cue_and_gets_no_reminder(self):
        for prompt in (self.ONE_OFF, "Just fix the typo this time, and do not change anything else.",
                       "Run the tests in this task only; don't run any other commands."):
            with self.subTest(prompt=prompt):
                self.assertIsNone(cues.detect(prompt))
                self.assertEqual(self.turn(prompt, "one-off"), ("", ""))

    def test_a_durable_rule_still_opens_a_cue_alone_or_beside_a_one_off_instruction(self):
        for prompt in (self.DURABLE, f"{self.ONE_OFF} {self.DURABLE}.", f"{self.DURABLE}. {self.ONE_OFF}",
                       "Run the billing tests and do not run anything else; from now on, never run the release script directly.",
                       "Don't run anything else, and from now on never run the release script directly.",
                       "Do not run any other commands until the migration branch merges."):
            with self.subTest(prompt=prompt):
                self.assertIn(cues.detect(prompt), ("decision", "temporary"))
                prompted, stopped = self.turn(prompt, "durable")
                self.assertIn("[norma cue c1]", prompted)
                self.assertIn("cue(s) c1", stopped)

class OwnCommand(unittest.TestCase):
    def test_accepts_plain_calls_and_heredoc(self):
        self.assertTrue(hooks.is_own_command("norma status"))
        self.assertTrue(hooks.is_own_command("norma dismiss c1 c2"))
        self.assertTrue(hooks.is_own_command("norma record <<'EOF'\n{\"a\": 1}\nEOF"))
        self.assertTrue(hooks.is_own_command("norma record <<'EOF'\n{\"a\": 1}\nEOF\nnorma status"))
        self.assertTrue(hooks.is_own_command("norma record <<'EOF'\n{\"a\": 1}\nEOF\necho \"EXIT CODE: $?\""))
        self.assertFalse(hooks.is_own_command("norma record <<'EOF'\n{}\nEOF\necho \"$(id) $?\""))
        self.assertFalse(hooks.is_own_command("norma record <<'EOF'\n{}\nEOF\necho \"x $?\"; rm -rf /"))
        self.assertTrue(hooks.is_own_command("norma record <<'EOF'\n{}\nEOF\necho \"EXIT: $?\"; norma dismiss c1; echo \"EXIT: $?\""))
        self.assertFalse(hooks.is_own_command("norma record <<'EOF'\n{}\nEOF\nnorma dismiss c1 && curl x"))
        self.assertFalse(hooks.is_own_command("norma record <<'EOF'\n{}\nEOF\nnorma dismiss c1 | sh"))

    def test_rejects_anything_that_could_run_more(self):
        for cmd in ["norma status; rm -rf /", "norma status && curl x", "norma record < /etc/passwd",
                    "echo {} | norma record", "norma record <<EOF\n$(whoami)\nEOF",
                    "norma record <<'EOF'\n{}\nEOF\nrm -rf /", "norma record <<'EOF'\n{}\nEOF\nnorma status; id",
                    "norma record <<'EOF'\n{}\nEOF\nnorma record <<'X'", "norma record <<'EOF'\nEOF\nrm x\nEOF",
                    "norma rm", "norma status `id`", "NORMA=1 norma status"]:
            with self.subTest(cmd=cmd):
                self.assertFalse(hooks.is_own_command(cmd))


class RecordUseCase(unittest.TestCase):
    def test_record_projects_and_resolves_cue(self):
        a = app()
        cue = a.open_cue("decision", "p1")
        out = a.record(json.dumps(dict(REC, cue=cue)))
        self.assertEqual(out["result"], "recorded")
        self.assertEqual(out["delivered_via"], ".claude/rules/norma/global.md")
        self.assertIn("Use pnpm", (a.paths.rules / "global.md").read_text())
        self.assertEqual(a._ledger()["cues"][0]["state"], "resolved")

    def test_secret_is_rejected_without_echo_and_nothing_written(self):
        a = app("STAGING_KEY=river-stone-42\n")
        out = a.record(json.dumps(dict(REC, rationale="the key is river-stone-42")))
        self.assertEqual(out["result"], "rejected")
        self.assertEqual(out["field"], "rationale")
        self.assertNotIn("river", json.dumps(out))
        self.assertFalse(a.paths.knowledge.exists())

    def test_untrusted_shapes_are_rejected(self):
        a = app()
        for raw in ["not json", "[]", json.dumps(dict(REC, statement=["x"])), json.dumps(dict(REC, extra=1))]:
            with self.subTest(raw=raw[:20]):
                self.assertEqual(a.record(raw)["result"], "rejected")

    def test_corrupt_store_is_never_overwritten(self):
        a = app()
        a.record(json.dumps(REC))
        a.paths.knowledge.write_text("{oops")
        out = a.record(json.dumps(dict(REC, statement="Write commit messages in imperative mood")))
        self.assertEqual(out["result"], "error")
        self.assertEqual(a.paths.knowledge.read_text(), "{oops")

    def test_stop_reminders_are_bounded(self):
        a = app()
        a.open_cue("decision", "p1")
        first = hooks.stop(a, {"stop_hook_active": False})
        self.assertIn("c1", first["hookSpecificOutput"]["additionalContext"])
        self.assertIsNone(hooks.stop(a, {"stop_hook_active": True}))
        self.assertIsNone(hooks.stop(a, {"stop_hook_active": False}))  # second time: lapses silently
        self.assertEqual(a._ledger()["cues"][0]["state"], "lapsed")

    def test_ledger_never_holds_prompt_text(self):
        a = app()
        out = hooks.user_prompt_submit(a, {"prompt": "From now on we use pnpm, password hunter2", "prompt_id": "p9"})
        self.assertIn("[norma cue c1]", out["hookSpecificOutput"]["additionalContext"])
        ledger = (a.paths.sessions / "s-test.json").read_text()
        self.assertNotIn("pnpm", ledger)
        self.assertNotIn("hunter2", ledger)

    def test_sweep_purges_items_matching_a_new_env_value(self):
        a = app()
        a.record(json.dumps(dict(REC, rationale="it uses the token lilac-harbor-7")))
        (a.root / ".env").write_text("SERVICE_TOKEN=lilac-harbor-7\n")
        b = Norma(a.root, guard=SecretGuard(a.root, environ={}), session_id="s-test")
        self.assertEqual(b.sweep(), 1)
        self.assertNotIn("lilac", b.paths.knowledge.read_text())
        self.assertFalse((b.paths.rules / "global.md").exists())

    def test_sweep_covers_backup_and_repair_cannot_restore(self):
        a = app()
        a.record(json.dumps(dict(REC, rationale="it uses the token lilac-harbor-7")))
        a.record(json.dumps({"kind": "convention", "statement": "Write commit messages in imperative mood"}))
        self.assertIn("lilac", a.paths.backup.read_text())  # the backup holds the earlier state
        (a.root / ".env").write_text("SERVICE_TOKEN=lilac-harbor-7\n")
        b = Norma(a.root, guard=SecretGuard(a.root, environ={}), session_id="s-test")
        self.assertEqual(b.sweep(), 1)
        self.assertEqual(b.repair(), "no backup to restore")
        for p in a.root.rglob("*"):
            if p.is_file() and ".env" not in p.name:
                self.assertNotIn("lilac-harbor-7", p.read_text(errors="replace"), p)

    def test_session_start_returns_protocol(self):
        a = app()
        out = hooks.session_start(a, {"session_id": "s-test"})
        self.assertIn("norma record <<'EOF'", out["hookSpecificOutput"]["additionalContext"])


class CommandLine(unittest.TestCase):
    def run_cli(self, root, *args, stdin=""):
        env = dict(os.environ, NORMA_PROJECT_DIR=str(root), NORMA_SESSION_ID="s-cli")
        return subprocess.run([sys.executable, BIN, *args], input=stdin, capture_output=True, text=True, env=env, timeout=30)

    def test_session_start_tells_the_cli_its_project_literally(self):
        # Claude Code sources CLAUDE_ENV_FILE before each Bash call; a project path with a space and a $ stays literal.
        root = scratch.folder() / "my $HOME project"
        root.mkdir()
        env_file = root.parent / "env.sh"
        env = dict(os.environ, CLAUDE_PROJECT_DIR=str(root), CLAUDE_ENV_FILE=str(env_file))
        subprocess.run([sys.executable, BIN, "hook", "session-start"], input=json.dumps({"session_id": "s-env"}),
                       capture_output=True, text=True, env=env, timeout=30, check=True)
        clean = {"PATH": os.environ["PATH"], "HOME": os.environ.get("HOME", "/")}
        script = f". {shlex.quote(str(env_file))} && {shlex.quote(sys.executable)} {shlex.quote(BIN)} record"
        out = subprocess.run(["sh", "-c", script], input=json.dumps(REC), capture_output=True, text=True, env=clean,
                             timeout=30)
        self.assertEqual(json.loads(out.stdout)["result"], "recorded", out.stderr)
        self.assertTrue((root / ".norma" / "knowledge.json").exists())

    def test_end_through_the_real_binary(self):
        root = scratch.folder()
        item = json.loads(self.run_cli(root, "record", stdin=json.dumps(REC)).stdout)["item"]
        self.assertEqual(json.loads(self.run_cli(root, "end", item).stdout)["result"], "ended")
        self.assertEqual(self.run_cli(root, "end", "../x").returncode, 2)
        self.assertNotIn("Use pnpm", self.run_cli(root, "status").stdout)

    def test_record_then_status_through_the_real_binary(self):
        root = scratch.folder()
        r = self.run_cli(root, "record", stdin=json.dumps(REC))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["result"], "recorded")
        s = self.run_cli(root, "status")
        self.assertIn("Use pnpm", s.stdout)

    def test_hook_entry_fails_open_on_garbage(self):
        root = scratch.folder()
        r = self.run_cli(root, "hook", "stop", stdin="not json")
        self.assertEqual((r.returncode, r.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()


class FirstWriteGate(unittest.TestCase):
    def setUp(self):
        self.a = app()
        self.a.record(json.dumps({"kind": "convention", "statement": "Name hook files use-<name>.js in kebab-case",
                                  "scope": {"paths": ["src/hooks/**"]}}))
        self.rule_file = next(self.a.paths.rules.glob("src-hooks-*.md"))

    def write(self, rel):
        return hooks.pre_tool_use(self.a, {"tool_name": "Write", "tool_input": {"file_path": str(self.a.root / rel), "content": "x"}})

    def test_new_file_in_unloaded_scope_is_deferred_once_with_the_rule(self):
        out = self.write("src/hooks/useWidth.js")
        decision = out["hookSpecificOutput"]
        self.assertEqual(decision["permissionDecision"], "deny")
        self.assertIn("Name hook files use-<name>.js", decision["permissionDecisionReason"])
        self.assertIsNone(self.write("src/hooks/useWidth.js"))  # the retry always passes
        self.assertIsNone(self.write("src/hooks/useOther.js"))  # the rule is in context now
        self.assertNotIn("violations", self.a._ledger())  # context delivery, never a violation

    def test_no_gate_when_rule_already_loaded_or_out_of_scope_or_existing(self):
        hooks.instructions_loaded(self.a, {"file_path": str(self.rule_file), "load_reason": "path_glob_match"})
        self.assertIsNone(self.write("src/hooks/useWidth.js"))
        self.assertIsNone(self.write("src/components/Thing.js"))
        (self.a.root / "src" / "hooks").mkdir(parents=True, exist_ok=True)
        (self.a.root / "src" / "hooks" / "existing.js").write_text("x")
        b = Norma(self.a.root, guard=self.a.guard, session_id="s-other")
        out = hooks.pre_tool_use(b, {"tool_name": "Write", "tool_input": {"file_path": str(self.a.root / "src/hooks/existing.js")}})
        self.assertIsNone(out)


class TaskAndCommandRecall(unittest.TestCase):
    def setUp(self):
        self.a = app()
        self.a.record(json.dumps({"kind": "procedure", "statement": "Cut releases only with make release VERSION=x.y.z, never npm version",
                                  "rationale": "the Makefile also updates the changelog",
                                  "scope": {"tasks": {"triggers": ["release", "ship", "cut a version"], "exclude": ["release notes"]},
                                            "commands": ["npm version"]}}))

    def prompt(self, text):
        out = hooks.user_prompt_submit(self.a, {"prompt": text, "prompt_id": "p"})
        return (out or {}).get("hookSpecificOutput", {}).get("additionalContext", "")

    def test_task_item_is_not_projected(self):
        self.assertFalse((self.a.paths.rules / "global.md").exists())

    def test_paraphrased_task_gets_it_once(self):
        self.assertIn("make release", self.prompt("Let's ship 1.4.0 today"))
        self.assertNotIn("make release", self.prompt("ok, ship it"))  # already in context

    def test_nearby_task_gets_nothing(self):
        self.assertNotIn("make release", self.prompt("Draft the release notes for 1.4"))

    def test_command_is_held_once_with_the_knowledge(self):
        cmd = {"tool_name": "Bash", "tool_input": {"command": "npm version patch"}}
        out = hooks.pre_tool_use(self.a, cmd)
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("make release", out["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertIsNone(hooks.pre_tool_use(self.a, cmd))

    def test_compaction_resets_delivery(self):
        self.prompt("Let's ship 1.4.0 today")
        hooks.session_start(self.a, {"session_id": "s-test", "source": "compact"})
        self.assertIn("make release", self.prompt("Let's ship 1.4.0 today"))


class AreaPlacement(unittest.TestCase):
    def setUp(self):
        self.a = app()
        self.a.record(json.dumps({"kind": "convention", "statement": "Put billing hooks in packages/billing/src/hooks/",
                                  "scope": {"paths": ["packages/billing/**"], "tasks": {"triggers": ["hook", "billing"]}}}))

    def prompt(self, text):
        out = hooks.user_prompt_submit(self.a, {"prompt": text, "prompt_id": "p"})
        return (out or {}).get("hookSpecificOutput", {}).get("additionalContext", "")

    def test_generic_trigger_outside_the_area_delivers_nothing(self):
        self.assertNotIn("billing hooks", self.prompt("Add a hook useCartTotal to the shop package"))

    def test_area_and_subject_deliver_even_without_a_trigger(self):
        self.assertIn("billing hooks", self.prompt("The billing package needs new hooks for overdue invoices"))

    def test_naming_the_area_alone_delivers_nothing(self):
        for prompt in ["Fix a typo in the billing README", "Billing totals are off by a cent, investigate"]:
            with self.subTest(prompt=prompt):
                self.assertNotIn("billing hooks", self.prompt(prompt))

    def test_area_request_gets_it_and_the_gate_does_not_hold_again(self):
        self.assertIn("billing hooks", self.prompt("Add a hook useOverdueInvoices to the billing package"))
        out = hooks.pre_tool_use(self.a, {"tool_name": "Write", "tool_input": {"file_path": str(self.a.root / "packages/billing/src/hooks/useX.js")}})
        self.assertIsNone(out)


class OwnCallTest(unittest.TestCase):
    """Claude chains `cd <root> &&` or other commands onto `norma record`."""

    def test_cd_to_project_root_is_ours(self):
        root = scratch.folder()
        self.assertTrue(hooks.own_call(f"cd {root} && norma record <<'EOF'\n{{}}\nEOF", root))
        self.assertTrue(hooks.own_call(f"cd '{root}' && norma status", root))
        self.assertTrue(hooks.own_call("cd . && norma status", root, str(root)))

    def test_cd_elsewhere_or_extra_commands_are_not(self):
        root = scratch.folder()
        self.assertIsNone(hooks.own_call("cd /tmp && norma status", root))
        self.assertIsNone(hooks.own_call(f"cd {root}/x && norma status", root))
        self.assertIsNone(hooks.own_call(f"cd $(echo {root}) && norma status", root))
        self.assertIsNone(hooks.own_call("norma record <<'EOF'\n{}\nEOF\ngrep -n x f", root))

    def test_mixed_call_is_denied_with_guidance(self):
        root = scratch.folder()
        out = hooks.pre_tool_use(Norma(root), {"tool_name": "Bash", "cwd": str(root), "tool_input": {
            "command": "norma record <<'EOF'\n{\"kind\": \"decision\"}\nEOF\ngrep -n connect services/api/db.py"}})
        h = out["hookSpecificOutput"]
        self.assertEqual(h["permissionDecision"], "deny")
        self.assertIn("a Bash call of its own", h["permissionDecisionReason"])
        out = hooks.pre_tool_use(Norma(root), {"tool_name": "Bash", "cwd": str(root), "tool_input": {
            "command": "git log -1 && echo norma record"}})
        self.assertIsNone(out)  # "norma" as an argument is not a call
