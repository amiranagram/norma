"""Scope matching. Pure and deterministic.

Path globs follow Claude Code's `paths:` rule semantics, so a hook-side match agrees with what
Claude Code itself loads: patterns are relative to the project root, a pattern without a slash
matches at any depth, a leading slash anchors to the root, and `**` spans directories.
"""
from __future__ import annotations

import functools
import re
from typing import Iterable, List


def _expand_braces(pattern: str) -> List[str]:
    m = re.search(r"\{([^{}]*)\}", pattern)
    if not m:
        return [pattern]
    out = []
    for alt in m.group(1).split(","):
        out.extend(_expand_braces(pattern[: m.start()] + alt + pattern[m.end():]))
    return out


def _to_regex(pattern: str) -> str:
    i, out = 0, []
    while i < len(pattern):
        c = pattern[i]
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif c == "*":
            out.append("[^/]*")
            i += 1
        elif c == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(c))
            i += 1
    return "".join(out)


@functools.lru_cache(maxsize=512)
def _compile(pattern: str) -> "re.Pattern[str]":
    alternatives = []
    for p in _expand_braces(pattern):
        if p.startswith("/"):
            p = p[1:]
        elif "/" not in p.rstrip("/"):
            p = "**/" + p
        p = p.rstrip("/")
        # A pattern also covers everything below a directory it names.
        alternatives.append(_to_regex(p) + "(?:/.*)?")
    return re.compile("^(?:" + "|".join(alternatives) + ")$")


def glob_match(pattern: str, rel_path: str) -> bool:
    rel = rel_path[2:] if rel_path.startswith("./") else rel_path
    return bool(_compile(pattern).match(rel))


def matches_any(patterns: Iterable[str], rel_path: str) -> bool:
    return any(glob_match(p, rel_path) for p in patterns)
