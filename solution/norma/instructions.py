"""Human-written instruction files (CLAUDE.md): reading candidate lines and editing one line surgically.

A line is addressed as `md:<relative path>#<hash of its text>`, so an edit only happens if the
exact line the agent saw is still there (concurrent edits are detected, never overwritten).
Lines inside code fences, HTML comments and tag blocks (e.g. <work-log> ... </work-log>) are
never offered or edited.
"""
from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from .secrets import SKIP_DIRS

NAMES = ("CLAUDE.md",)
MAX_DEPTH = 4
REF = re.compile(r"^md:(?P<file>[A-Za-z0-9_./ -]{1,200})#(?P<hash>[0-9a-f]{8})$")
PREFIX = re.compile(r"^(?P<prefix>\s*(?:[-*+]|\d+[.)])\s+)(?P<text>.*)$")
OPEN_TAG = re.compile(r"^\s*<([A-Za-z][\w-]*)(\s[^>]*)?>\s*$")
MANAGED = re.compile(r"; k-[0-9a-f]{6,12}\)_\s*$")


class LineChanged(Exception):
    pass


def instruction_files(root: Path) -> List[Path]:
    root = Path(root)
    found = [p for p in (root / "CLAUDE.md", root / ".claude" / "CLAUDE.md") if p.is_file()]
    base = len(root.parts)
    for dirpath, dirnames, filenames in os.walk(root):
        depth = len(Path(dirpath).parts) - base
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".") and depth < MAX_DEPTH]
        if depth == 0:
            continue
        for name in NAMES:
            if name in filenames:
                found.append(Path(dirpath) / name)
    return found


def text_hash(text: str) -> str:
    return hashlib.sha1(" ".join(text.split()).encode()).hexdigest()[:8]


def scope_for(rel_file: str) -> Dict[str, Any]:
    parent = str(Path(rel_file).parent)
    if parent in (".", ".claude"):
        return {}
    return {"paths": [parent + "/**"]}


def candidate_lines(root: Path) -> List[Dict[str, Any]]:
    """Human-written instruction lines, as pseudo-items the consolidation step can compare against."""
    out = []
    for path in instruction_files(root):
        rel = path.relative_to(root).as_posix()
        fence = comment = False
        tag: Optional[str] = None
        for lineno, raw in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            s = raw.strip()
            if s.startswith("```") or s.startswith("~~~"):
                fence = not fence
                continue
            if fence:
                continue
            if comment or s.startswith("<!--"):
                comment = "-->" not in s
                continue
            if tag:
                if s == f"</{tag}>":
                    tag = None
                continue
            m = OPEN_TAG.match(s)
            if m and f"</{m.group(1)}>" not in s:
                tag = m.group(1)
                continue
            if not s or s.startswith("#") or s.startswith("|") or s.startswith(">") or MANAGED.search(s):
                continue
            pm = PREFIX.match(raw)
            prefix, text = (pm.group("prefix"), pm.group("text").strip()) if pm else ("", s)
            if not (8 <= len(text) <= 400):
                continue
            out.append({"id": f"md:{rel}#{text_hash(text)}", "file": rel, "lineno": lineno, "prefix": prefix,
                        "statement": text, "raw": raw, "scope": scope_for(rel), "status": "active"})
    return out


def find(lines: List[Dict[str, Any]], ref: str) -> Optional[Dict[str, Any]]:
    matches = [l for l in lines if l["id"] == ref]
    return matches[0] if len(matches) == 1 else None


def replace_line(text: str, old_raw: str, new_raw: Optional[str]) -> str:
    """Replace (or with new_raw=None, delete) exactly one occurrence of old_raw; anything else is untouched."""
    lines = text.split("\n")
    hits = [i for i, l in enumerate(lines) if l == old_raw]
    if len(hits) != 1:
        raise LineChanged("the line is no longer in the file exactly once")
    i = hits[0]
    if new_raw is None:
        del lines[i]
    else:
        lines[i] = new_raw
    return "\n".join(lines)


def managed_line_for(text: str, item_id: str) -> Optional[str]:
    hits = [l for l in text.split("\n") if l.rstrip().endswith(f"; {item_id})_")]
    return hits[0] if len(hits) == 1 else None


def is_managed(raw: str) -> bool:
    return bool(MANAGED.search(raw))


def line_hash(raw: str) -> str:
    """What Norma wrote on a line, kept with the item, so a line a person edited since is told apart."""
    return hashlib.sha1(raw.encode()).hexdigest()[:8]


def neighbours(lines: List[str], idx: int) -> Dict[str, Optional[str]]:
    """Where lines[idx] is: the nearest lines around it that Norma does not manage (they still mark the place after
    other Norma lines beside it are removed or rewritten), and its immediate neighbours (its place among those)."""
    return {"anchor": next((lines[i] for i in range(idx - 1, -1, -1) if not is_managed(lines[i])), None),
            "following": next((lines[i] for i in range(idx + 1, len(lines)) if not is_managed(lines[i])), None),
            "prev": lines[idx - 1] if idx > 0 else None, "next": lines[idx + 1] if idx + 1 < len(lines) else None}


def put_back(text: str, raw: str, anchor: Optional[str], following: Optional[str] = None,
             prev: Optional[str] = None, nxt: Optional[str] = None) -> str:
    """Put a removed line back between `anchor` and `following`, with only Norma lines allowed between the two;
    among those, after `prev` or before `nxt` when either is still there, otherwise last."""
    lines = text.split("\n")
    if raw in lines:
        raise LineChanged("the line is already there")

    def gap_end(i: int) -> Optional[int]:
        j = i + 1
        while j < len(lines) and lines[j] != following and is_managed(lines[j]):
            j += 1
        if following is None:
            return j
        return j if j < len(lines) and lines[j] == following else None
    starts = [-1] if anchor is None else [i for i, l in enumerate(lines) if l == anchor]
    hits = [(i, gap_end(i)) for i in starts if gap_end(i) is not None]
    if len(hits) != 1:
        raise LineChanged("the lines around it changed, so it is unclear where it was")
    i, j = hits[0]
    gap = lines[i + 1:j]
    if prev is not None and (prev == anchor or prev in gap):
        at = i + 1 + (gap.index(prev) + 1 if prev in gap else 0)
    elif nxt is not None and nxt in gap:
        at = i + 1 + gap.index(nxt)
    else:
        at = j
    lines.insert(at, raw)
    return "\n".join(lines)
