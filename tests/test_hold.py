import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

from norma import hooks

import scratch
import test_staged
from test_why import CLEAN_ENV, snapshot, stored

TOKEN = "heron7cluster"


def project():
    root = scratch.folder()
    (root / ".git").mkdir()
    (root / "packages/billing").mkdir(parents=True)
    return root


def plugin_and_instruction_bytes(root):
    out = ""
    for p in list((root / ".norma").rglob("*")) + list((root / ".claude").rglob("*")) + list(root.glob("CLAUDE.md")):
        if p.is_file():
            out += p.read_text(errors="replace")
    return out


class Hold(unittest.TestCase):
    def setUp(self):
        self.root = project()
        self.tx = self.root.parent / (self.root.name + ".jsonl")
        self.tx.write_text("")

    def say(self, pid, prompt):
        with open(self.tx, "a") as f:
            f.write(json.dumps({"type": "user", "promptId": pid, "message": {"role": "user", "content": prompt}}) + "\n")
        return hooks.run("user-prompt-submit", json.dumps({"session_id": "s1", "cwd": str(self.root), "prompt": prompt,
                                                           "prompt_id": pid, "transcript_path": str(self.tx)}))

    def event(self, name, pid, **extra):
        return hooks.run(name, json.dumps(dict({"session_id": "s1", "cwd": str(self.root), "prompt_id": pid,
                                                "transcript_path": str(self.tx)}, **extra)))

    def record_decision(self, pid):
        return self.event("pre-tool-use", pid, tool_name="Bash",
                          tool_input={"command": "norma record <<'EOF'\n{}\nEOF"})["hookSpecificOutput"]["permissionDecision"]

    def test_declined_content_leaves_no_trace_in_any_plugin_file(self):
        out = self.say("p1", f"From now on we always deploy billing to {TOKEN}, but don't remember this: it's a one-off.")
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("asked not to remember", ctx)
        self.assertNotIn("[norma cue", ctx)
        self.assertEqual(self.record_decision("p1"), "deny")
        self.event("post-tool-use-failure", "p1", tool_name="Bash", error="Exit code 1\nno",
                   tool_input={"command": f"cd packages/billing && npm run deploy --target={TOKEN}"})
        self.event("post-tool-use", "p1", tool_name="Bash", tool_response={"stdout": "ok"},
                   tool_input={"command": f"make deploy-billing TARGET={TOKEN}"})
        self.assertIsNone(self.event("stop", "p1"))
        self.assertNotIn(TOKEN, plugin_and_instruction_bytes(self.root))
        self.assertFalse((self.root / ".norma").exists())  # nothing written at all
        # The next, ordinary request is not held.
        self.assertIn("[norma cue", self.say("p2", "From now on we always run billing tests from the repo root.")
                      ["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(self.record_decision("p2"), "allow")

    def test_no_file_writes_means_nothing_is_written(self):
        out = self.say("p1", "Don't write any files. From now on we always run billing tests from the repo root; is that set up?")
        self.assertIn("no file writes", out["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(self.record_decision("p1"), "deny")
        self.event("post-tool-use-failure", "p1", tool_name="Bash", error="Exit code 1\nno",
                   tool_input={"command": "cd packages/billing && npm test"})
        self.assertFalse((self.root / ".norma").exists())

    def test_leaving_code_untouched_still_allows_recording(self):
        out = self.say("p1", "Don't modify the code. From now on we always run billing tests from the repo root.")
        self.assertIn("[norma cue", out["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(self.record_decision("p1"), "allow")

    def test_a_prompt_missing_from_the_transcript_is_not_held(self):
        self.assertEqual(self.event("pre-tool-use", "nope", tool_name="Bash",
                                    tool_input={"command": "norma status"})["hookSpecificOutput"]["permissionDecision"], "allow")


def cli_commands():
    """Every subcommand `norma` dispatches, read from the CLI's source, so a new one cannot be missed."""
    src = (Path(test_staged.BIN).parent.parent / "norma" / "cli.py").read_text()
    found = set(re.findall(r'cmd == "([a-z-]+)"', src))
    for group in re.findall(r"cmd in \(([^)]*)\)", src):
        found |= set(re.findall(r'"([a-z-]+)"', group))
    return found - {"hook"}  # run by Claude Code's hooks, never approved as Claude's own call


class HeldCommitCheck(unittest.TestCase):
    """A "don't change any files" turn through the real binary's prompt and PreToolUse hooks: enabling or disabling
    the commit check is denied and no file changes; an ordinary turn still runs both; the lookups still run."""

    def make(self, enable):
        self.root, _, self.k, _ = test_staged.project(enable=enable)
        self.tx = self.root.parent / (self.root.name + ".jsonl")
        self.tx.write_text("")

    def hook(self, event, pid, **data):
        env = dict(CLEAN_ENV)
        env.pop("CLAUDE_ENV_FILE", None)
        out = subprocess.run([sys.executable, test_staged.BIN, "hook", event], capture_output=True, text=True, env=env,
                             timeout=30, input=json.dumps(dict({"session_id": "s-hold", "cwd": str(self.root),
                                                                "prompt_id": pid, "transcript_path": str(self.tx)}, **data))).stdout
        return json.loads(out) if out.strip() else {}

    def turn(self, pid, prompt):
        with open(self.tx, "a") as f:
            f.write(json.dumps({"type": "user", "promptId": pid, "message": {"role": "user", "content": prompt}}) + "\n")
        return self.hook("user-prompt-submit", pid, prompt=prompt)

    def decision(self, pid, command):
        out = self.hook("pre-tool-use", pid, tool_name="Bash", tool_input={"command": command})
        return (out.get("hookSpecificOutput") or {}).get("permissionDecision")

    def run_approved(self, pid, command):
        """What Claude Code does with the call: run it only if the hook approved it."""
        self.assertEqual(self.decision(pid, command), "allow", command)
        return subprocess.run([sys.executable, test_staged.BIN, *command.split()[1:]], cwd=self.root, env=CLEAN_ENV,
                              capture_output=True, text=True, timeout=30)

    def hold(self):
        ctx = self.turn("p1", "Is the commit check on for the migrations rule? Don't change any files.")
        self.assertIn("no file writes", ctx["hookSpecificOutput"]["additionalContext"])

    def test_enabling_a_disabled_rule_is_denied_on_a_held_turn(self):
        self.make(enable=False)
        self.hold()
        before = snapshot(self.root)
        self.assertEqual(self.decision("p1", f"norma enable-check {self.k}"), "deny")
        self.assertEqual(self.decision("p1", f"norma enable-check {self.k} --no-exception"), "deny")
        self.assertEqual(snapshot(self.root), before)
        self.assertNotIn("staged_check", stored(self.root, self.k))

    def test_disabling_an_enabled_rule_is_denied_on_a_held_turn(self):
        self.make(enable=True)
        self.hold()
        before = snapshot(self.root)
        self.assertEqual(self.decision("p1", f"norma disable-check {self.k}"), "deny")
        self.assertEqual(snapshot(self.root), before)
        self.assertIn("staged_check", stored(self.root, self.k))

    def test_lookups_still_run_on_a_held_turn_and_change_nothing(self):
        self.make(enable=True)
        self.hold()
        before = snapshot(self.root)
        self.assertEqual(self.run_approved("p1", "norma status").returncode, 0)
        self.assertIn(self.k, self.run_approved("p1", f"norma why {self.k}").stdout)
        self.assertEqual(self.run_approved("p1", "norma check --staged").returncode, 0)
        self.assertEqual(snapshot(self.root), before)

    def test_an_ordinary_turn_still_enables_and_disables(self):
        self.make(enable=False)
        self.turn("p1", "Check staged commits against the migrations rule too.")
        out = self.run_approved("p1", f"norma enable-check {self.k}")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("staged_check", stored(self.root, self.k))
        self.turn("p2", "Stop checking commits against it.")
        out = self.run_approved("p2", f"norma disable-check {self.k}")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertNotIn("staged_check", stored(self.root, self.k))

    def test_every_command_that_changes_state_is_held(self):
        self.make(enable=True)
        commands = cli_commands()
        self.assertEqual(commands, set(hooks.ALLOWED_SUBCOMMANDS))  # every CLI command is one the hook judges
        changing = commands - set(hooks.READ_ONLY_SUBCOMMANDS)
        self.assertTrue({"enable-check", "disable-check", "record", "forget", "repair"} <= changing)
        for prompt in ("Don't change any files.", "Don't remember this."):
            pid = "p-" + prompt[:9]
            self.turn(pid, prompt)
            for sub in sorted(changing):
                command = f"norma {sub} {self.k}" if sub not in ("record", "reconcile", "repair", "undo") else f"norma {sub}"
                if sub == "record":
                    command += " <<'EOF'\n{}\nEOF"
                with self.subTest(prompt=prompt, command=command):
                    self.assertTrue(hooks.is_own_command(command))
                    self.assertEqual(self.decision(pid, command), "deny")
                # A changing call after a read-only one's heredoc is held too, not judged by the first call alone.
                chained = f"norma status <<'EOF'\nx\nEOF\n{command.splitlines()[0]}"
                if sub != "record":
                    with self.subTest(prompt=prompt, command=chained):
                        self.assertTrue(hooks.is_own_command(chained))
                        self.assertEqual(self.decision(pid, chained), "deny")


if __name__ == "__main__":
    unittest.main()
