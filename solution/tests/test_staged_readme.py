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
import json, os, sys
top, mode = os.environ["FAKE_TOP"], os.environ.get("FAKE_MODE", "cache")
if sys.argv[1:4] != ["plugin", "list", "--json"]:
    sys.exit(1)
entry = {"id": "norma@norma", "version": "0.2.0", "scope": "project", "projectPath": top,
         "enabled": os.getcwd() == top and mode != "none", "installPath": os.environ["FAKE_SOLUTION"]}
if mode == "folder":
    entry.update(installPath="/nonexistent/cache/norma/0.2.0", readFromFolder=os.environ["FAKE_SOLUTION"])
print(json.dumps([{"id": "other@x", "enabled": True, "installPath": "/nonexistent"}, entry]))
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

    def test_run_once_from_a_subdirectory_with_the_installed_or_folder_plugin(self):
        write(self.root, "migrations/legacy/0001_init.sql", "drop table t;\n")
        git(self.root, "add", "-A")
        for mode in ("cache", "folder"):
            code, out = self.sh(self.run_once, cwd=self.root / "migrations", FAKE_MODE=mode)
            self.assertEqual(code, 0, out)
            self.assertIn("norma: this commit breaks 1 project rule", out)
            self.assertIn("exit 1", out)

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

    def test_the_hook_stops_with_a_reason_when_no_norma_is_enabled(self):
        self.sh(self.install_hook)
        write(self.root, "app/models.py", "x = 5\n")
        code, out = self.sh("git commit -qam x", FAKE_MODE="none")
        self.assertNotEqual(code, 0)
        self.assertIn("no Norma plugin is enabled for this project", out)


if __name__ == "__main__":
    unittest.main()
