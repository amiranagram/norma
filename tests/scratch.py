"""Test folders live under one directory per run, removed when the run ends; child processes use it too."""
import atexit
import os
import shutil
import tempfile
from pathlib import Path

ROOT = os.path.realpath(tempfile.mkdtemp(prefix="norma-tests-"))  # macOS: /var is a link to /private/var
atexit.register(shutil.rmtree, ROOT, True)
os.environ["TMPDIR"] = tempfile.tempdir = ROOT


def folder() -> Path:
    return Path(tempfile.mkdtemp(dir=ROOT))
