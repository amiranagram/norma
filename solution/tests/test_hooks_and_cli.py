import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from precedent import cues, hooks
from precedent.secrets import SecretGuard
from precedent.service import Precedent

BIN = str(Path(__file__).resolve().parent.parent / "bin" / "precedent")
REC = {"kind": "decision", "statement": "Use pnpm for package scripts, never npm", "rationale": "CI only has pnpm"}


def app(env=""):
    root = Path(tempfile.mkdtemp())
    if env:
        (root / ".env").write_text(env)
    return Precedent(root, guard=SecretGuard(root, environ={}), session_id="s-test")


class Cues(unittest.TestCase):
    def test_detects_durable_wording(self):
        for text, label in [
            ("From now on we use pnpm in this repo", "decision"),
            ("We decided to keep all dates in UTC", "decision"),
            ("Don't touch the checkout page until the redesign is merged", "temporary"),
            ("No, that's wrong: tests go next to the source file", "correction"),
            ("Remember that staging deploys need a VPN", "remember"),
            ("Never edit files in generated/", "decision"),
        ]:
            with self.subTest(text=text):
                self.assertEqual(cues.detect(text), label)

    def test_ignores_ordinary_requests(self):
        for text in ["Add a lint script to package.json", "Rename foo to bar in utils.ts",
                     "Why does the build fail?", "/precedent:status", "loop until the queue is empty"]:
            with self.subTest(text=text):
                self.assertIsNone(cues.detect(text))


class OwnCommand(unittest.TestCase):
    def test_accepts_plain_calls_and_heredoc(self):
        self.assertTrue(hooks.is_own_command("precedent status"))
        self.assertTrue(hooks.is_own_command("precedent dismiss c1 c2"))
        self.assertTrue(hooks.is_own_command("precedent record <<'EOF'\n{\"a\": 1}\nEOF"))

    def test_rejects_anything_that_could_run_more(self):
        for cmd in ["precedent status; rm -rf /", "precedent status && curl x", "precedent record < /etc/passwd",
                    "echo {} | precedent record", "precedent record <<EOF\n$(whoami)\nEOF",
                    "precedent record <<'EOF'\n{}\nEOF\nrm -rf /", "precedent record <<'EOF'\nEOF\nrm x\nEOF",
                    "precedent rm", "precedent status `id`", "PRECEDENT=1 precedent status"]:
            with self.subTest(cmd=cmd):
                self.assertFalse(hooks.is_own_command(cmd))


class RecordUseCase(unittest.TestCase):
    def test_record_projects_and_resolves_cue(self):
        a = app()
        cue = a.open_cue("decision", "p1")
        out = a.record(json.dumps(dict(REC, cue=cue)))
        self.assertEqual(out["result"], "recorded")
        self.assertEqual(out["delivered_via"], ".claude/rules/precedent/global.md")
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
        self.assertIn("[precedent cue c1]", out["hookSpecificOutput"]["additionalContext"])
        ledger = (a.paths.sessions / "s-test.json").read_text()
        self.assertNotIn("pnpm", ledger)
        self.assertNotIn("hunter2", ledger)

    def test_sweep_purges_items_matching_a_new_env_value(self):
        a = app()
        a.record(json.dumps(dict(REC, rationale="it uses the token lilac-harbor-7")))
        (a.root / ".env").write_text("SERVICE_TOKEN=lilac-harbor-7\n")
        b = Precedent(a.root, guard=SecretGuard(a.root, environ={}), session_id="s-test")
        self.assertEqual(b.sweep(), 1)
        self.assertNotIn("lilac", b.paths.knowledge.read_text())
        self.assertFalse((b.paths.rules / "global.md").exists())

    def test_session_start_returns_protocol(self):
        a = app()
        out = hooks.session_start(a, {"session_id": "s-test"})
        self.assertIn("precedent record <<'EOF'", out["hookSpecificOutput"]["additionalContext"])


class CommandLine(unittest.TestCase):
    def run_cli(self, root, *args, stdin=""):
        env = dict(os.environ, PRECEDENT_PROJECT_DIR=str(root), PRECEDENT_SESSION_ID="s-cli")
        return subprocess.run([sys.executable, BIN, *args], input=stdin, capture_output=True, text=True, env=env, timeout=30)

    def test_record_then_status_through_the_real_binary(self):
        root = Path(tempfile.mkdtemp())
        r = self.run_cli(root, "record", stdin=json.dumps(REC))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["result"], "recorded")
        s = self.run_cli(root, "status")
        self.assertIn("Use pnpm", s.stdout)

    def test_hook_entry_fails_open_on_garbage(self):
        root = Path(tempfile.mkdtemp())
        r = self.run_cli(root, "hook", "stop", stdin="not json")
        self.assertEqual((r.returncode, r.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
