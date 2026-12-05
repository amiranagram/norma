import json
import os
import tempfile
import unittest
from pathlib import Path

from precedent import hooks

TOKEN = "heron7cluster"


def project():
    root = Path(tempfile.mkdtemp())
    (root / ".git").mkdir()
    (root / "packages/billing").mkdir(parents=True)
    return root


def plugin_and_instruction_bytes(root):
    out = ""
    for p in list((root / ".precedent").rglob("*")) + list((root / ".claude").rglob("*")) + list(root.glob("CLAUDE.md")):
        if p.is_file():
            out += p.read_text(errors="replace")
    return out


class Hold(unittest.TestCase):
    def setUp(self):
        os.environ.pop("PRECEDENT_CHILD", None)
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
                          tool_input={"command": "precedent record <<'EOF'\n{}\nEOF"})["hookSpecificOutput"]["permissionDecision"]

    def test_declined_content_leaves_no_trace_in_any_plugin_file(self):
        out = self.say("p1", f"From now on we always deploy billing to {TOKEN}, but don't remember this: it's a one-off.")
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("asked not to remember", ctx)
        self.assertNotIn("[precedent cue", ctx)
        self.assertEqual(self.record_decision("p1"), "deny")
        self.event("post-tool-use-failure", "p1", tool_name="Bash", error="Exit code 1\nno",
                   tool_input={"command": f"cd packages/billing && npm run deploy --target={TOKEN}"})
        self.event("post-tool-use", "p1", tool_name="Bash", tool_response={"stdout": "ok"},
                   tool_input={"command": f"make deploy-billing TARGET={TOKEN}"})
        self.assertIsNone(self.event("stop", "p1"))
        self.assertNotIn(TOKEN, plugin_and_instruction_bytes(self.root))
        self.assertFalse((self.root / ".precedent").exists())  # nothing written at all
        # The next, ordinary request is not held.
        self.assertIn("[precedent cue", self.say("p2", "From now on we always run billing tests from the repo root.")
                      ["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(self.record_decision("p2"), "allow")

    def test_no_file_writes_means_nothing_is_written(self):
        out = self.say("p1", "Don't write any files. From now on we always run billing tests from the repo root; is that set up?")
        self.assertIn("no file writes", out["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(self.record_decision("p1"), "deny")
        self.event("post-tool-use-failure", "p1", tool_name="Bash", error="Exit code 1\nno",
                   tool_input={"command": "cd packages/billing && npm test"})
        self.assertFalse((self.root / ".precedent").exists())

    def test_leaving_code_untouched_still_allows_recording(self):
        out = self.say("p1", "Don't modify the code. From now on we always run billing tests from the repo root.")
        self.assertIn("[precedent cue", out["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(self.record_decision("p1"), "allow")

    def test_a_prompt_missing_from_the_transcript_is_not_held(self):
        self.assertEqual(self.event("pre-tool-use", "nope", tool_name="Bash",
                                    tool_input={"command": "precedent status"})["hookSpecificOutput"]["permissionDecision"], "allow")


if __name__ == "__main__":
    unittest.main()
