"""Persistence boundary. `persist` is the only function in Norma that writes file content.

Every byte is checked by the SecretGuard *before* anything touches disk (no temp file, no
backup, no directory entry is created for rejected content). Writes are atomic
(temp + fsync + rename) and read-modify-write cycles run under an exclusive flock.
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from .secrets import SecretGuard

EMPTY = {"version": 1, "items": []}


class SecretRejected(Exception):
    def __init__(self, path: Path, findings: List[str]):
        super().__init__(f"withheld {path.name}: possible secret ({', '.join(sorted(set(findings)))})")
        self.path = path
        self.findings = findings


class StoreCorrupt(Exception):
    pass


class Paths:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.dir = self.root / ".norma"
        self.knowledge = self.dir / "knowledge.json"
        self.local = self.dir / "local"
        self.lock = self.local / "lock"
        self.backup = self.local / "knowledge.json.bak"
        self.sessions = self.local / "sessions"
        self.undo = self.local / "undo.jsonl"
        self.rules = self.root / ".claude" / "rules" / "norma"


def persist(path: Path, text: str, guard: SecretGuard, check: Optional[str] = None) -> None:
    """Write `text` atomically. `check` narrows the secret check to the bytes Norma introduces;
    it is only used for surgical edits of a person's own file (CLAUDE.md), where the rest of the
    file is theirs, not ours."""
    findings = guard.findings(text if check is None else check)
    if findings:
        raise SecretRejected(path, findings)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / f".{path.name}.tmp-{os.getpid()}"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def remove(path: Path) -> None:
    with contextlib.suppress(FileNotFoundError):
        path.unlink()


def ensure_local(paths: Paths, guard: SecretGuard) -> None:
    gitignore = paths.local / ".gitignore"
    if not gitignore.exists():
        persist(gitignore, "# Norma operational state: machine-local, never committed.\n*\n", guard)


def _clean_stale_temp(*dirs: Path) -> None:
    for d in dirs:
        if d.is_dir():
            for p in d.glob(".*.tmp-*"):
                with contextlib.suppress(OSError):
                    p.unlink()


@contextlib.contextmanager
def locked(paths: Paths, guard: SecretGuard) -> Iterator[None]:
    """The store lock. Taking it deletes leftover temp files, so every write Norma stages (temp file, then
    rename) must happen while it is held: the first-use .gitignore is written here, after the flock."""
    paths.local.mkdir(parents=True, exist_ok=True)
    with open(paths.lock, "a") as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        try:
            _clean_stale_temp(paths.dir, paths.local, paths.rules, paths.sessions)
            ensure_local(paths, guard)
            yield
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def _parse(text: str, source: Path) -> Dict[str, Any]:
    try:
        data = json.loads(text)
    except ValueError as e:
        raise StoreCorrupt(f"{source} is not valid JSON ({e.msg} at line {e.lineno})") from None
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        raise StoreCorrupt(f"{source} does not hold a Norma knowledge store")
    for item in data["items"]:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or "status" not in item:
            raise StoreCorrupt(f"{source} holds a malformed item")
    return data


def load_knowledge(paths: Paths) -> Dict[str, Any]:
    if not paths.knowledge.exists():
        return {"version": 1, "items": []}
    return _parse(paths.knowledge.read_text(encoding="utf-8"), paths.knowledge)


def dump(data: Dict[str, Any]) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def save_knowledge(paths: Paths, data: Dict[str, Any], guard: SecretGuard) -> None:
    text = dump(data)
    findings = guard.findings(text)  # check first, so not even the backup is written for rejected data
    if findings:
        raise SecretRejected(paths.knowledge, findings)
    if paths.knowledge.exists():
        current = paths.knowledge.read_text(encoding="utf-8")
        with contextlib.suppress(StoreCorrupt, SecretRejected):
            _parse(current, paths.knowledge)
            persist(paths.backup, current, guard)
    persist(paths.knowledge, text, guard)


def repair(paths: Paths, guard: SecretGuard) -> str:
    if not paths.backup.exists():
        return "no backup to restore"
    text = paths.backup.read_text(encoding="utf-8")
    _parse(text, paths.backup)
    persist(paths.knowledge, text, guard)
    return "restored .norma/knowledge.json from the last good copy"


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path: Path, data: Any, guard: SecretGuard) -> None:
    persist(path, json.dumps(data, indent=1) + "\n", guard)
