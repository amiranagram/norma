"""`norma check --staged`: a proposed commit checked against a rule Norma learned, outside Claude.

The demonstration rule: "Freeze changes under migrations/legacy/ until the migration branch merges. The README
is an exception." The user enables it as a staged check; the policy is read from the index."""
import hashlib
import json
import os
import subprocess
import unittest
from pathlib import Path

from norma import staged, store
from norma.secrets import SecretGuard
from norma.service import Norma

import scratch
from test_lifecycle import DAY, Clock

BIN = str(Path(__file__).resolve().parents[1] / "solution" / "bin" / "norma")
TODAY = DAY.date().isoformat()


def git(root, *args, check=True):
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")
    # No auto maintenance: a detached gc would write .git/objects/maintenance.lock under a later snapshot.
    return subprocess.run(["git", "-c", "maintenance.auto=false", "-c", "gc.auto=0", *args], cwd=root, check=check, capture_output=True, text=True, env=env)


def write(root, rel, text):
    p = Path(root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


def app(root):
    return Norma(root, guard=SecretGuard(root, environ={}), now=Clock(DAY), session_id="s1")


def record(a, **kw):
    out = a.record(json.dumps(dict({"kind": "constraint", "speaker": "user", "resolution": {"new": True}}, **kw)))
    assert out["result"] == "recorded", out
    return out["item"]


FREEZE = dict(statement="Freeze changes under migrations/legacy/ until the migration branch merges.",
              rationale="The migration branch rewrites these files; edits here would conflict.",
              scope={"paths": ["migrations/legacy/**"]}, guard={"paths": ["migrations/legacy/**"]},
              conditions=[{"type": "branch_merged", "branch": "migration"}])
README_OK = dict(statement="The README under migrations/legacy/ may still be edited.",
                 scope={"paths": ["migrations/legacy/README.md"]})


def project(enable=True, commit_policy=True):
    """main with migrations/legacy/{0001_init.sql,README.md}, a migration branch, the rule and its exception."""
    root = scratch.folder()
    git(root, "init", "-q", "-b", "main")
    write(root, "migrations/legacy/0001_init.sql", "create table t (id int);\n")
    write(root, "migrations/legacy/README.md", "# legacy migrations\n")
    write(root, "app/models.py", "x = 1\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "init")
    git(root, "checkout", "-qb", "migration")
    write(root, "migrations/new/0001_init.sql", "create table t (id bigint);\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "rewrite migrations")
    git(root, "checkout", "-q", "main")
    a = app(root)
    k = record(a, **FREEZE)
    x = record(a, **README_OK, resolution={"narrows": k})
    if enable:
        assert a.enable_check(k)["result"] == "enabled"
    if commit_policy:
        git(root, "add", "-A")  # the policy and the rule files Norma generated
        git(root, "commit", "-qm", "norma policy")
    return root, a, k, x


def check(root, cwd=None):
    return staged.evaluate(Path(cwd or root), today=TODAY)


def cli(cwd, *args):
    p = subprocess.run(["python3", BIN, "check", "--staged", *args], cwd=cwd, capture_output=True, text=True,
                       env={k: v for k, v in os.environ.items() if k not in ("NORMA_PROJECT_DIR", "CLAUDE_PROJECT_DIR")})
    return p.returncode, p.stdout + p.stderr


class Verdicts(unittest.TestCase):
    def setUp(self):
        self.root, self.a, self.k, self.x = project()

    def test_the_readme_exception_passes(self):
        write(self.root, "migrations/legacy/README.md", "# legacy migrations\n\nFrozen until the rewrite lands.\n")
        git(self.root, "add", "-A")
        code, lines = check(self.root)
        self.assertEqual(code, 0, lines)
        self.assertIn("nothing breaks it", lines[-1])

    def test_a_protected_edit_fails_with_path_rule_and_reason(self):
        write(self.root, "migrations/legacy/0001_init.sql", "create table t (id int, name text);\n")
        git(self.root, "add", "-A")
        code, lines = check(self.root)
        text = "\n".join(lines)
        self.assertEqual(code, 1, text)
        self.assertIn("migrations/legacy/0001_init.sql (modified)", text)
        self.assertIn(f"rule {self.k}: Freeze changes under migrations/legacy/", text)
        self.assertIn("why: The migration branch rewrites these files", text)
        self.assertIn("applies until: branch migration is merged into main", text)
        self.assertIn(f"exception: migrations/legacy/README.md ({self.x})", text)

    def test_additions_deletions_and_renames_into_or_out_of_the_area(self):
        cases = {
            "added": lambda: write(self.root, "migrations/legacy/0002_more.sql", "select 1;\n"),
            "deleted": lambda: git(self.root, "rm", "-q", "migrations/legacy/0001_init.sql"),
            "renamed to": lambda: git(self.root, "mv", "migrations/legacy/0001_init.sql", "app/0001_init.sql"),
            "renamed from": lambda: git(self.root, "mv", "app/models.py", "migrations/legacy/models.py"),
        }
        for word, change in cases.items():
            with self.subTest(word):
                git(self.root, "reset", "-q", "--hard")
                git(self.root, "clean", "-qfd")
                change()
                git(self.root, "add", "-A")
                code, lines = check(self.root)
                self.assertEqual(code, 1, lines)
                self.assertIn(word, "\n".join(lines))

    def test_a_rename_of_the_readme_onto_a_protected_name_is_caught_and_unrelated_changes_pass(self):
        git(self.root, "mv", "migrations/legacy/README.md", "migrations/legacy/NOTES.md")
        code, lines = check(self.root)
        self.assertEqual(code, 1)
        self.assertIn("migrations/legacy/NOTES.md (renamed from migrations/legacy/README.md)", "\n".join(lines))
        git(self.root, "reset", "-q", "--hard")
        write(self.root, "app/models.py", "x = 2\n")
        git(self.root, "add", "-A")
        self.assertEqual(check(self.root)[0], 0)
        self.assertEqual(check(self.root)[0], 0)  # nothing staged at all after a reset is clean too

    def test_the_same_result_from_a_subdirectory_through_the_command(self):
        write(self.root, "migrations/legacy/0001_init.sql", "drop table t;\n")
        git(self.root, "add", "-A")
        top = cli(self.root)
        sub = cli(self.root / "migrations" / "legacy")
        self.assertEqual(top[0], 1)
        self.assertEqual(top, sub)

    def test_a_merged_branch_releases_the_rule_with_claude_closed(self):
        write(self.root, "migrations/legacy/0001_init.sql", "drop table t;\n")
        git(self.root, "add", "-A")
        self.assertEqual(check(self.root)[0], 1)
        git(self.root, "stash", "-q")
        git(self.root, "merge", "-q", "--no-ff", "-m", "merge migration", "migration")
        git(self.root, "stash", "pop", "-q")
        git(self.root, "add", "-A")
        code, lines = check(self.root)
        self.assertEqual(code, 0, lines)
        self.assertIn(f"{self.k} no longer applies: branch migration was merged into main", "\n".join(lines))
        stored = json.loads((self.root / ".norma/knowledge.json").read_text())
        self.assertEqual([i["status"] for i in stored["items"] if i["id"] == self.k], ["active"])  # store untouched

    def test_a_passed_end_date_releases_it_in_memory(self):
        root, a, k, _ = project(enable=False, commit_policy=False)
        dated = record(a, statement="Do not change app/models.py until the review is done.", scope={"paths": ["app/**"]},
                       guard={"paths": ["app/models.py"]}, conditions=[{"type": "until_date", "date": TODAY}])
        a.enable_check(dated)
        git(root, "add", "-A")
        git(root, "commit", "-qm", "policy")
        write(root, "app/models.py", "x = 3\n")
        git(root, "add", "-A")
        self.assertEqual(staged.evaluate(root, today=TODAY)[0], 1)
        self.assertEqual(staged.evaluate(root, today="2099-01-01")[0], 0)


class WhatCountsAsPolicy(unittest.TestCase):
    def test_unstaged_edits_are_ignored_both_protected_and_policy(self):
        root, a, k, _ = project()
        write(root, "migrations/legacy/0001_init.sql", "drop table t;\n")  # not staged
        self.assertEqual(check(root)[0], 0)
        git(root, "add", "-A")
        a.disable_check(k)                                                   # unstaged policy edit
        code, lines = check(root)
        self.assertEqual(code, 1)
        self.assertIn("has unstaged changes; the staged version was used", "\n".join(lines))
        (root / ".norma/knowledge.json").write_text("{ not json")           # even a broken unstaged policy
        self.assertEqual(check(root)[0], 1)

    def test_a_commit_that_changes_the_rule_and_its_files_together_is_judged_by_the_staged_rule(self):
        """The staged policy is authoritative, so a deliberate change of a rule travels with
        the files it affects in one commit, visible to review through the note and the policy diff."""
        root, a, k, _ = project()
        write(root, "migrations/legacy/0001_init.sql", "drop table t;\n")
        git(root, "add", "migrations/legacy/0001_init.sql")
        self.assertEqual(check(root)[0], 1)
        a.disable_check(k)                                     # the rule is turned off in the same commit
        git(root, "add", ".norma/knowledge.json")
        code, lines = check(root)
        self.assertEqual(code, 0, lines)
        self.assertIn("this commit changes .norma/knowledge.json; the staged version is the one checked", "\n".join(lines))
        git(root, "reset", "-q", "--hard")
        write(root, "migrations/legacy/0002_fix.sql", "select 1;\n")  # or narrowed by a new exception, staged with it
        record(a, statement="Hotfix files 0002_* may be added under migrations/legacy/.",
               scope={"paths": ["migrations/legacy/0002_*"]}, resolution={"narrows": k})
        git(root, "add", "-A")
        self.assertEqual(check(root)[0], 0)
        git(root, "reset", "-q", "HEAD", "--", ".norma/knowledge.json")  # the same files without the rule change fail
        self.assertEqual(check(root)[0], 1)

    def test_unconfigured_projects_pass_and_say_why(self):
        root = scratch.folder()
        git(root, "init", "-q", "-b", "main")
        write(root, "a.txt", "a\n")
        git(root, "add", "-A")
        code, lines = check(root)
        self.assertEqual((code, "no Norma policy in this repository" in lines[0]), (0, True))
        r2, a, k, _ = project(commit_policy=False)
        code, lines = check(r2)
        self.assertEqual(code, 0)
        self.assertIn("is not staged or committed", lines[0])
        self.assertIn("git add .norma/knowledge.json", lines[0])
        r3, *_ = project(enable=False)
        code, lines = check(r3)
        self.assertEqual(code, 0)
        self.assertIn("no rule is enabled as a staged check", lines[-1])

    def test_a_broken_staged_policy_is_an_operational_error(self):
        root, a, k, _ = project()
        for text, why in [("{ not json", "not valid JSON"), ('{"items": 3}', "does not hold a Norma knowledge store")]:
            (root / ".norma/knowledge.json").write_text(text)
            git(root, "add", ".norma/knowledge.json")
            code, lines = check(root)
            self.assertEqual(code, 2)
            self.assertIn(why, lines[0])
        data = json.loads(git(root, "show", "HEAD:.norma/knowledge.json").stdout)
        for i in data["items"]:
            if i["id"] == k:
                i["guard"] = {"paths": "migrations/legacy/**"}
        (root / ".norma/knowledge.json").write_text(json.dumps(data))
        git(root, "add", ".norma/knowledge.json")
        code, lines = check(root)
        self.assertEqual(code, 2)
        self.assertIn(f"rule {k}: its guard.paths is not a list", lines[0])

    def test_a_commit_that_removes_the_policy_is_reported(self):
        root, *_ = project()
        git(root, "rm", "-q", "--cached", ".norma/knowledge.json")
        code, lines = check(root)
        self.assertEqual(code, 0)
        self.assertIn("this commit removes .norma/knowledge.json", lines[0])

    def test_outside_a_repository_is_an_operational_error(self):
        code, lines = check(scratch.folder())
        self.assertEqual(code, 2)
        self.assertIn("not inside a git work tree", lines[0])


class InitialCommit(unittest.TestCase):
    def setUp(self):
        self.root = scratch.folder()
        git(self.root, "init", "-q", "-b", "main")
        a = app(self.root)
        k = record(a, statement="Never change files under vendor/; they are generated.",
                   scope={"paths": ["vendor/**"]}, guard={"paths": ["vendor/**"]})
        a.enable_check(k)
        git(self.root, "add", ".norma/knowledge.json")

    def test_compared_with_the_empty_tree(self):
        write(self.root, "src/main.py", "print(1)\n")
        git(self.root, "add", "-A")
        self.assertEqual(check(self.root)[0], 0)
        write(self.root, "vendor/lib.js", "x\n")
        git(self.root, "add", "-A")
        code, lines = check(self.root)
        self.assertEqual(code, 1)
        self.assertIn("vendor/lib.js (added)", "\n".join(lines))


class Eligibility(unittest.TestCase):
    def setUp(self):
        self.root, self.a, self.k, self.x = project(enable=False, commit_policy=False)

    def test_only_a_user_stated_path_restriction_can_be_enabled(self):
        cmd = record(self.a, statement="Never run scripts/deploy.sh directly; use make deploy.",
                     scope={"commands": ["scripts/deploy.sh"]}, guard={"commands": ["scripts/deploy.sh"]})
        reminder = record(self.a, statement="Keep functions in app/ short.", scope={"paths": ["app/**"]})
        lesson = record(self.a, kind="procedure", speaker="observed", statement="Run the app tests with make test.",
                        scope={"paths": ["app/**"]})
        for item, word in [(cmd, "restricts no files"), (reminder, "restricts no files"), (lesson, "observed"),
                           (self.x, "is an exception")]:
            out = self.a.enable_check(item)
            self.assertEqual(out["result"], "rejected", item)
            self.assertIn(word, out["reason"])
        self.assertEqual(self.a.enable_check(self.k)["result"], "enabled")
        self.assertIn("[checked on commits]", self.a.status())

    def test_a_hand_marked_ineligible_rule_is_ignored_with_a_note(self):
        cmd = record(self.a, statement="Never run scripts/deploy.sh directly; use make deploy.",
                     scope={"commands": ["scripts/deploy.sh"]}, guard={"commands": ["scripts/deploy.sh"]})
        data = json.loads((self.root / ".norma/knowledge.json").read_text())
        for i in data["items"]:
            if i["id"] == cmd:
                i["staged_check"] = True
        (self.root / ".norma/knowledge.json").write_text(json.dumps(data))
        git(self.root, "add", "-A")
        code, lines = check(self.root)
        self.assertEqual(code, 0)
        self.assertIn(f"ignored: {cmd} restricts no files", "\n".join(lines))


def snapshot(root):
    """Every file under the work tree and .git (bytes and mtime), so any write shows."""
    out = {}
    for dirpath, _, files in os.walk(root):
        for f in files:
            p = Path(dirpath) / f
            out[str(p.relative_to(root))] = (hashlib.sha1(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns)
    return out


class ReadOnly(unittest.TestCase):
    def test_repeated_runs_change_nothing_anywhere(self):
        root, *_ = project()
        write(root, "migrations/legacy/0001_init.sql", "drop table t;\n")
        git(root, "add", "-A")
        write(root, "app/models.py", "x = 9\n")  # an unstaged edit stays unstaged
        before = snapshot(root)
        results = {check(root)[0] for _ in range(3)} | {cli(root)[0] for _ in range(2)}
        self.assertEqual(results, {1})
        self.assertEqual(snapshot(root), before)

    def test_it_never_reaches_a_write(self):
        root, *_ = project()
        calls = []
        saved = store.persist, store.remove
        store.persist = lambda *a, **k: calls.append(a)
        store.remove = lambda *a, **k: calls.append(a)
        try:
            check(root)
        finally:
            store.persist, store.remove = saved
        self.assertEqual(calls, [])


class AsAPreCommitHook(unittest.TestCase):
    def test_git_commit_is_stopped_and_allowed(self):
        root, *_ = project()
        hook = root / ".git" / "hooks" / "pre-commit"
        hook.write_text(f"#!/bin/sh\nexec python3 {BIN} check --staged\n")
        hook.chmod(0o755)
        write(root, "migrations/legacy/0001_init.sql", "drop table t;\n")
        head = git(root, "rev-parse", "HEAD").stdout
        failed = git(root, "commit", "-qam", "edit frozen", check=False)  # -a: git uses a temporary index
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("this commit breaks 1 project rule", failed.stdout + failed.stderr)
        self.assertEqual(git(root, "rev-parse", "HEAD").stdout, head)
        git(root, "checkout", "-q", "--", "migrations/legacy/0001_init.sql")
        write(root, "migrations/legacy/README.md", "# legacy\n\nnotes\n")
        self.assertEqual(git(root, "commit", "-qam", "readme", check=False).returncode, 0)



class ClaudeSide(unittest.TestCase):
    def test_the_new_commands_are_norma_calls_and_nothing_chained_is(self):
        from norma import hooks
        for c in ("norma check --staged", "norma enable-check k-1b60ce", "norma disable-check k-1b60ce"):
            self.assertTrue(hooks.is_own_command(c), c)
        for c in ("norma check --staged; git commit -qm x", "norma enable-check k-1b60ce && rm -rf migrations"):
            self.assertFalse(hooks.is_own_command(c), c)

    def test_the_rule_file_says_commits_are_checked(self):
        root, a, k, _ = project()
        text = "".join(f.read_text() for f in (root / ".claude/rules/norma").glob("*.md"))
        self.assertIn("Commits are checked against it (`norma check --staged`).", text)


if __name__ == "__main__":
    unittest.main()
