"""`norma why <k-id>` through the real binary: the saved store explained, read-only, with Claude closed."""
import hashlib
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from norma import explain

import scratch
from test_staged import BIN, git, project, record, write

CLEAN_ENV = {k: v for k, v in os.environ.items() if k not in ("NORMA_PROJECT_DIR", "CLAUDE_PROJECT_DIR", "NORMA_SESSION_ID")}


def row(label):
    return explain._row(label, "")


def why(cwd, *args):
    p = subprocess.run([sys.executable, BIN, "why", *args], cwd=cwd, capture_output=True, text=True, env=CLEAN_ENV,
                       timeout=30)
    return p.returncode, p.stdout, p.stderr


def snapshot(root):
    """Every path under the project (git's own files included) with a hash of its content."""
    out = {}
    for p in sorted(Path(root).rglob("*")):
        rel = p.relative_to(root).as_posix()
        out[rel] = hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else "dir"
    return out


def stored(root, item_id):
    data = json.loads((Path(root) / ".norma" / "knowledge.json").read_text())
    return next(i for i in data["items"] if i["id"] == item_id)


class ActiveRuleWithException(unittest.TestCase):
    def setUp(self):
        self.root, self.a, self.k, self.x = project()

    def test_explains_the_rule_and_names_its_exception(self):
        code, out, err = why(self.root, self.k)
        self.assertEqual(code, 0, err)
        self.assertIn("Freeze changes under migrations/legacy/ until the migration branch merges.", out)
        self.assertIn(row("Why") + "The migration branch rewrites these files; edits here would conflict.", out)
        self.assertIn(row("From") + "the user, 2026-12-06, stated in conversation", out)
        self.assertIn(row("Applies to") + "files matching migrations/legacy/**", out)
        self.assertIn(row("Would end") + "when branch migration is merged into main", out)
        self.assertIn(row("Status") + "active", out)
        self.assertIn(row("Exceptions") + f"{self.x} [active] The README under migrations/legacy/ may still be edited. "
                      "(in migrations/legacy/README.md)", out)
        self.assertIn("staged commits are checked against it", out)
        self.assertNotIn("Ended by", out)
        self.assertNotIn("Replaced by", out)

    def test_the_exception_names_its_rule(self):
        code, out, _ = why(self.root, self.x)
        self.assertEqual(code, 0)
        self.assertIn(row("Exception to") + f"{self.k} [active] Freeze changes", out)
        self.assertNotIn("Why:", out)  # no rationale was given: the field is left out, not invented

    def test_a_lookup_changes_nothing_in_a_fresh_clone(self):
        clone = scratch.folder() / "clone"
        git(self.root.parent, "clone", "-q", str(self.root), str(clone))
        self.assertFalse((clone / ".norma" / "local").exists())
        before = snapshot(clone)
        code, out, err = why(clone, self.k)
        self.assertEqual(code, 0, err)
        self.assertIn(self.x, out)
        self.assertEqual(snapshot(clone), before)
        self.assertFalse((clone / ".norma" / "local").exists())
        self.assertEqual(git(clone, "status", "--porcelain").stdout, "")

    def test_a_lookup_in_the_working_project_changes_nothing(self):
        before = snapshot(self.root)
        why(self.root, self.k)
        why(self.root, "k-000000")
        self.assertEqual(snapshot(self.root), before)


class RetiredByMerge(unittest.TestCase):
    def setUp(self):
        self.root, self.a, self.k, self.x = project()
        self.a.check_lifecycle()  # a session sees the migration branch ahead of main
        git(self.root, "merge", "-q", "--no-ff", "-m", "merge migration", "migration")

    def test_a_lookup_does_not_check_the_merge_itself(self):
        before = snapshot(self.root)
        code, out, _ = why(self.root, self.k)
        self.assertEqual(code, 0)
        self.assertIn(row("Status") + "active", out)  # reported as saved: only a session start retires it
        self.assertIn("Norma checks this when a Claude session starts", out)
        self.assertEqual(snapshot(self.root), before)

    def test_says_what_would_have_ended_it_and_what_did(self):
        self.assertEqual([e["event"] for e in self.a.check_lifecycle()], ["ended"])
        code, out, err = why(self.root, self.k)
        self.assertEqual(code, 0, err)
        self.assertIn(row("Was to end") + "when branch migration is merged into main", out)
        self.assertIn(row("Status") + "retired on 2026-12-06", out)
        self.assertIn(row("Ended by") + "branch migration was merged into main", out)
        self.assertNotIn("Would end", out)
        self.assertNotIn("Norma checks this", out)
        self.assertIn(row("Guard") + "not enforced now; while in force it reminds Claude", out)
        self.assertIn(row("Exceptions") + f"{self.x} [retired]", out)  # it ended with its rule
        code, out, _ = why(self.root, self.x)
        self.assertIn(row("Ended by") + f"the rule it was an exception to ({self.k}) ended", out)

    def test_ended_by_the_user_is_not_reported_as_observed(self):
        self.a.end(self.k)
        _, out, _ = why(self.root, self.k)
        self.assertIn(row("Ended by") + "the user said it no longer applies (Norma did not observe the end condition itself)", out)


class Uncertain(unittest.TestCase):
    def setUp(self):
        self.root, self.a, self.k, self.x = project()

    def test_a_deleted_branch_nobody_saw_unmerged_stays_unverified(self):
        git(self.root, "branch", "-q", "spike")  # at main's commit: no work of its own seen yet
        k = record(self.a, statement="Do not edit app/models.py until the spike branch merges.",
                   conditions=[{"type": "branch_merged", "branch": "spike"}])
        git(self.root, "branch", "-qD", "spike")
        self.assertEqual([e["event"] for e in self.a.check_lifecycle()], ["note"])
        _, out, _ = why(self.root, k)
        self.assertIn(row("Status") + "active", out)
        self.assertIn("spike had been deleted; Norma can’t verify whether it was merged into main, so the rule "
                      "still applies", out)
        self.assertNotIn("Ended by", out)

    def test_a_branch_deleted_unmerged_is_said_so(self):
        git(self.root, "branch", "-qD", "migration")  # a session saw it ahead of main when the rule was recorded
        self.a.check_lifecycle()
        _, out, _ = why(self.root, self.k)
        self.assertIn(row("Status") + "active", out)
        self.assertIn("at the last check migration had been deleted without its work being merged into main", out)

    def test_needs_review_keeps_the_recorded_doubt(self):
        write(self.root, "scripts/deploy.sh", "#!/bin/sh\necho deploy\n")
        k = record(self.a, statement="Never run scripts/deploy.sh by hand.", resolution={"new": True})
        os.remove(self.root / "scripts" / "deploy.sh")
        self.a.check_lifecycle()
        self.assertEqual(stored(self.root, k)["status"], "needs-review")
        _, out, _ = why(self.root, k)
        self.assertIn(row("Status") + "needs review: scripts/deploy.sh no longer exists and no replacement was found", out)
        self.assertIn(f"not delivered or enforced until the user confirms it (norma confirm {k})", out)


class Replacement(unittest.TestCase):
    def test_superseded_rule_names_its_replacement_both_ways(self):
        root, a, k, x = project(enable=False)
        new = record(a, statement="Freeze changes under migrations/legacy/ until the migration branch merges; "
                                  "seed files too.", scope={"paths": ["migrations/legacy/**"]},
                     conditions=[{"type": "branch_merged", "branch": "migration"}], resolution={"supersedes": [k]})
        _, out, _ = why(root, k)
        self.assertIn(row("Replaced by") + f"{new} [active]", out)
        self.assertIn(row("Ended by") + "replaced by a newer rule", out)
        _, out, _ = why(root, new)
        self.assertIn(row("Replaced") + f"{k} [retired]", out)
        self.assertIn(row("Exceptions") + f"{x} [active]", out)  # the exception moved to the new rule


class Unknown(unittest.TestCase):
    def test_unknown_id_fails_with_a_diagnostic(self):
        root, *_ = project(enable=False)
        code, out, err = why(root, "k-000000")
        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertIn("norma: no rule k-000000 in", err)
        self.assertIn("norma status", err)

    def test_no_store_at_all(self):
        root = scratch.folder()
        code, _, err = why(root, "k-abcdef")
        self.assertEqual(code, 1)
        self.assertIn("there is no", err)
        self.assertEqual(list(root.iterdir()), [])

    def test_malformed_id_and_missing_argument(self):
        root = scratch.folder()
        for args in (("../x",), (), ("k-abcdef", "k-123456"), ("--output=x",)):
            code, _, err = why(root, *args)
            self.assertEqual(code, 2, args)
            self.assertIn("usage: norma why <k-id>", err)

    def test_corrupt_store_is_reported_not_repaired(self):
        root = scratch.folder()
        write(root, ".norma/knowledge.json", "{not json")
        code, _, err = why(root, "k-abcdef")
        self.assertEqual(code, 2)
        self.assertIn("cannot read the store", err)
        self.assertEqual((root / ".norma" / "knowledge.json").read_text(), "{not json")

    def test_help_lists_why(self):
        p = subprocess.run([sys.executable, BIN, "--help"], capture_output=True, text=True, env=CLEAN_ENV, timeout=30)
        self.assertIn("why <k-id>", p.stdout)


class Approval(unittest.TestCase):
    """PreToolUse through the real binary: a plain `norma why <id>` is approved like `norma status`, on an ordinary
    turn and on one that asked for no file writes; malformed and compound forms keep the existing checks."""

    def setUp(self):
        self.root, self.a, self.k, self.x = project(enable=False)
        self.tx = self.root.parent / (self.root.name + ".jsonl")
        self.tx.write_text("")

    def hook(self, event, pid, **data):
        env = dict(CLEAN_ENV)
        env.pop("CLAUDE_ENV_FILE", None)
        out = subprocess.run([sys.executable, BIN, "hook", event], capture_output=True, text=True, env=env, timeout=30,
                             input=json.dumps(dict({"session_id": "s-why", "cwd": str(self.root), "prompt_id": pid,
                                                    "transcript_path": str(self.tx)}, **data))).stdout
        return json.loads(out) if out.strip() else {}

    def turn(self, pid, prompt):
        with open(self.tx, "a") as f:
            f.write(json.dumps({"type": "user", "promptId": pid, "message": {"role": "user", "content": prompt}}) + "\n")
        return self.hook("user-prompt-submit", pid, prompt=prompt)

    def decision(self, pid, command):
        out = self.hook("pre-tool-use", pid, tool_name="Bash", tool_input={"command": command})
        return (out.get("hookSpecificOutput") or {}).get("permissionDecision")

    def test_ordinary_turn(self):
        self.turn("p1", f"What is rule {self.k} about?")
        self.assertEqual(self.decision("p1", f"norma why {self.k}"), "allow")
        self.assertEqual(self.decision("p1", "norma status"), "allow")
        self.assertEqual(self.decision("p1", f"cd {self.root} && norma why {self.k}"), "allow")

    def test_no_writes_turn_allows_the_lookup_and_still_refuses_writes(self):
        ctx = self.turn("p1", f"Why did rule {self.k} end? Don't change any files.")["hookSpecificOutput"]["additionalContext"]
        self.assertIn("no file writes", ctx)
        before = snapshot(self.root)
        self.assertEqual(self.decision("p1", f"norma why {self.k}"), "allow")
        self.assertEqual(self.decision("p1", "norma status"), "allow")
        self.assertEqual(self.decision("p1", f"norma end {self.k}"), "deny")
        self.assertEqual(snapshot(self.root), before)

    def test_malformed_and_compound_forms_are_not_approved(self):
        self.turn("p1", "Look up a rule.")
        for command in ("norma why", "norma why k-zz", f"norma why {self.k} {self.x}", "norma why ../x",
                        f"norma why {self.k}; rm -rf .norma", f"norma why {self.k} && curl example.invalid",
                        f"norma why {self.k} | sh", f"norma why $(cat x)", f"cd /tmp && norma why {self.k}",
                        f"norma why {self.k} <<'EOF'\nx\nEOF"):
            with self.subTest(command=command):
                self.assertNotEqual(self.decision("p1", command), "allow")

    def test_session_instructions_point_at_why(self):
        from norma import hooks
        self.assertIn("run `norma why <id>`", hooks.PROTOCOL)


class Pure(unittest.TestCase):
    def test_an_item_with_only_an_id_and_a_status_explains_without_inventing(self):
        out = explain.explain({"id": "k-abcdef", "status": "active"}, [])
        for absent in ("Why:", "From:", "Would end", "Exceptions", "Guard", "History"):
            self.assertNotIn(absent, out)
        self.assertIn(row("Applies to") + "the whole project", out)


if __name__ == "__main__":
    unittest.main()
