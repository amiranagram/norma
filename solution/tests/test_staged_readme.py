"""The README's staged-check instructions, run literally (M8 installation pass): the shell blocks of
"Check a commit outside Claude" against a stand-in `claude` that answers `plugin list --json` the way Claude
Code 2.1 does (a project-scope plugin is enabled only from the project root; `readFromFolder` for a plugin
installed from a local folder)."""
import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from test_staged import git, project, write

README = Path(__file__).resolve().parents[2] / "README.md"
SOLUTION = Path(__file__).resolve().parents[1]

FAKE_CLAUDE = r'''#!/usr/bin/env python3
# What Claude Code 2.1.337 prints (probed in an isolated config): "enabled" is whether norma@norma is enabled by the
# settings in force in the current directory, repeated on every entry, including other projects' installs.
import json, os, sys
top, mode, sol = os.environ["FAKE_TOP"], os.environ.get("FAKE_MODE", "cache"), os.environ["FAKE_SOLUTION"]
if sys.argv[1:4] != ["plugin", "list", "--json"]:
    sys.exit(1)
user = mode in ("user", "ambiguous")
on = mode not in ("none", "otheronly") and (user or os.getcwd() == top)
other = {"id": "norma@other", "scope": "user", "enabled": True, "installPath": "/nonexistent/norma-other"}
mine = {"id": "norma@norma", "version": "0.2.0", "scope": "project", "projectPath": top, "enabled": on, "installPath": sol}
elsewhere = {"id": "norma@norma", "scope": "local", "projectPath": "/nonexistent/project", "enabled": on,
             "installPath": "/nonexistent/elsewhere"}
if mode == "folder":
    mine.update(installPath="/nonexistent/cache/norma/0.2.0", readFromFolder=sol)
entries = [other, mine, elsewhere]
if user:
    entries.insert(1, {"id": "norma@norma", "scope": "user", "enabled": on,
                       "installPath": sol if mode == "user" else "/nonexistent/cache/norma/0.1.0"})
if mode == "otheronly":
    entries = [other]
print(json.dumps(entries))
'''


def blocks():
    if not README.is_file():
        raise unittest.SkipTest("README.md is not next to solution/ (installed copy)")
    text = README.read_text()
    section = text[text.index("## Check a commit outside Claude"):text.index("## What gets written where")]
    found = re.findall(r"```\n(.*?)```", section, re.S)
    assert len(found) == 2, found
    return found


class ReadmeInstructions(unittest.TestCase):
    def setUp(self):
        self.run_once, self.install_hook = blocks()
        self.root, self.a, self.k, _ = project()
        self.bin = Path(tempfile.mkdtemp())
        (self.bin / "claude").write_text(FAKE_CLAUDE)
        (self.bin / "claude").chmod(0o755)
        self.env = dict(os.environ, PATH=f"{self.bin}:{os.environ['PATH']}", FAKE_TOP=str(self.root),
                        FAKE_SOLUTION=str(SOLUTION), GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
                        GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")
        for k in ("NORMA_PROJECT_DIR", "CLAUDE_PROJECT_DIR"):
            self.env.pop(k, None)

    def sh(self, script, cwd=None, **env):
        p = subprocess.run(["sh", "-c", script], cwd=cwd or self.root, capture_output=True, text=True,
                           env=dict(self.env, **env))
        return p.returncode, p.stdout + p.stderr

    def test_run_once_from_a_subdirectory_picks_norma_at_norma_installed_for_this_project(self):
        write(self.root, "migrations/legacy/0001_init.sql", "drop table t;\n")
        git(self.root, "add", "-A")
        # norma@other is listed first, and another project's install of norma@norma is listed as enabled too
        for mode in ("cache", "folder", "user"):
            with self.subTest(mode):
                code, out = self.sh(self.run_once, cwd=self.root / "migrations", FAKE_MODE=mode)
                self.assertEqual(code, 0, out)
                self.assertIn("norma: this commit breaks 1 project rule", out)
                self.assertIn("exit 1", out)

    def test_run_once_stops_with_a_diagnostic_when_no_install_or_more_than_one_applies(self):
        for mode, said in (("none", "no enabled norma@norma install applies to"),
                           ("otheronly", "no enabled norma@norma install applies to"),
                           ("ambiguous", "more than one norma@norma install applies to")):
            with self.subTest(mode):
                code, out = self.sh(self.run_once, cwd=self.root / "app", FAKE_MODE=mode)
                self.assertIn(said, out)
                self.assertIn("exit 2", out)
                self.assertNotIn("nonexistent/norma-other/bin", out)
                self.assertNotIn("not found", out)
        self.assertIn("/nonexistent/cache/norma/0.1.0", self.sh(self.run_once, FAKE_MODE="ambiguous")[1])

    def test_the_hook_keeps_an_existing_hook_runs_it_first_and_installs_once(self):
        old = self.root / ".git/hooks/pre-commit"
        old.write_text("#!/bin/sh\necho previous hook ran\n[ ! -e STOP ]\n")
        old.chmod(0o755)
        self.assertEqual(self.sh(self.install_hook)[0], 0)
        hook = old.read_text()
        self.assertIn("check --staged", hook)
        self.assertIn("previous hook ran", (self.root / ".git/hooks/pre-commit.before-norma").read_text())
        self.assertEqual(self.sh(self.install_hook)[0], 0)  # run again: nothing moves
        self.assertEqual(old.read_text(), hook)
        self.assertIn("previous hook ran", (self.root / ".git/hooks/pre-commit.before-norma").read_text())

        write(self.root, "migrations/legacy/0001_init.sql", "drop table t;\n")
        code, out = self.sh("git commit -qam 'edit frozen'")
        self.assertNotEqual(code, 0)
        self.assertIn("previous hook ran", out)
        self.assertIn("this commit breaks 1 project rule", out)
        git(self.root, "checkout", "-q", "--", "migrations/legacy/0001_init.sql")
        write(self.root, "migrations/legacy/README.md", "# legacy\n\nnotes\n")
        code, out = self.sh("git commit -qam readme")
        self.assertEqual(code, 0, out)
        write(self.root, "STOP", "")
        write(self.root, "app/models.py", "x = 5\n")
        self.assertNotEqual(self.sh("git commit -qam 'previous hook says no'")[0], 0)  # its verdict still counts

    def test_the_hook_stops_with_a_reason_unless_exactly_one_install_applies(self):
        self.sh(self.install_hook)
        write(self.root, "app/models.py", "x = 5\n")
        for mode in ("none", "otheronly", "ambiguous"):
            with self.subTest(mode):
                code, out = self.sh("git commit -qam x", FAKE_MODE=mode)
                self.assertNotEqual(code, 0)
                self.assertIn("applies to", out)
                self.assertIn("commit not checked", out)
        self.assertEqual(self.sh("git commit -qam x", FAKE_MODE="user")[0], 0)


if __name__ == "__main__":
    unittest.main()
