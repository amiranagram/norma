"""Scope matching. Pure and deterministic.

Path globs follow Claude Code's `paths:` rule semantics, so a hook-side match agrees with what
Claude Code itself loads: patterns are relative to the project root, a pattern without a slash
matches at any depth, a leading slash anchors to the root, and `**` spans directories.
"""
from __future__ import annotations

import fnmatch
import functools
import re
import shlex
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


# ---- task scope: deterministic phrase matching with light stemming ------------------------------
def stem(word: str) -> str:
    w = word.lower()
    for suffix in ("ing", "ed", "es", "s"):
        if len(w) > len(suffix) + 2 and w.endswith(suffix):
            w = w[: -len(suffix)]
            break
    if len(w) > 3 and w[-1] == w[-2] and w[-1] not in "aeiouls":
        w = w[:-1]  # shipp -> ship
    if len(w) > 3 and w.endswith("e"):
        w = w[:-1]  # release -> releas, matching releas(ing|ed)
    return w


FILLER = {"a", "an", "the"}
MAX_GAP = 1  # extra words allowed between consecutive trigger words ("cut a NEW version")


def _words(text: str) -> List[str]:
    return [stem(w) for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in FILLER]


def _spans(phrase: str, words: List[str]) -> List[range]:
    """Occurrences of the phrase's words in order, each within MAX_GAP words of the previous."""
    p = _words(phrase)
    if not p:
        return []
    out = []
    for start, w in enumerate(words):
        if w != p[0]:
            continue
        pos, ok = start, True
        for nxt in p[1:]:
            window = words[pos + 1 : pos + 2 + MAX_GAP]
            if nxt not in window:
                ok = False
                break
            pos = pos + 1 + window.index(nxt)
        if ok:
            out.append(range(start, pos + 1))
    return out


def task_matches(tasks: dict, prompt: str) -> bool:
    """True when a trigger phrase occurs in the prompt and is not vetoed by an exclusion.

    An exclusion that overlaps a trigger occurrence ("release notes" over "release") vetoes only
    that occurrence; an exclusion sharing no word with any trigger vetoes the whole prompt.
    """
    words = _words(prompt)
    triggers = tasks.get("triggers", [])
    hits = [s for t in triggers for s in _spans(t, words)]
    if not hits:
        return False
    trigger_words = {w for t in triggers for w in _words(t)}
    blocked: set = set()
    for ex in tasks.get("exclude", []):
        spans = _spans(ex, words)
        if spans and not (set(_words(ex)) & trigger_words):
            return False
        for s in spans:
            blocked.update(s)
    return any(not (set(h) & blocked) for h in hits)


# ---- operation scope: argv-prefix matching of shell commands ----------------------------------
SEGMENT = re.compile(r"&&|\|\||;|\||\n")
ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")


def _argv(segment: str) -> List[str]:
    try:
        argv = shlex.split(segment, comments=False)
    except ValueError:
        argv = segment.split()
    while argv and (ASSIGNMENT.match(argv[0]) or argv[0] in ("sudo", "command", "exec", "time")):
        argv = argv[1:]
    return argv


def command_matches(patterns: Iterable[str], command: str) -> bool:
    """True when any simple command in `command` starts with a pattern's argv (shell globs allowed per word)."""
    segments = [_argv(s) for s in SEGMENT.split(command)]
    for pattern in patterns:
        pat = _argv(pattern)
        if pat and pat[-1] == "*":
            pat = pat[:-1]  # a trailing bare * just means "with any arguments"
        if not pat:
            continue
        for argv in segments:
            if len(argv) >= len(pat) and all(fnmatch.fnmatchcase(a, p) for a, p in zip(argv, pat)):
                return True
    return False


# ---- areas: the distinctive words of a path scope ------------------------------------------------
GENERIC_SEGMENTS = {"packages", "package", "apps", "app", "src", "lib", "libs", "source", "services", "modules",
                    "components", "internal", "pkg", "cmd", "test", "tests", "spec", "docs", "public", "assets",
                    "hooks", "utils", "common", "shared", "core", "main", "index", "js", "ts"}


def area_words(paths: Iterable[str]) -> set:
    words = set()
    for p in paths:
        segs = p.rstrip("/").split("/")
        if not p.endswith("/") and not any(ch in segs[-1] for ch in "*?{["):
            segs = segs[:-1]  # it names a file (Makefile, services/billing/app.py): only directories are areas
        for seg in segs:
            if any(ch in seg for ch in "*?{["):
                continue
            for w in re.findall(r"[a-z0-9]+", seg.lower()):
                if w not in GENERIC_SEGMENTS and not w.isdigit() and len(w) > 2:
                    words.add(w)
    return words


def area_mentioned(paths: Iterable[str], prompt: str) -> bool:
    """A path-scoped item reaches a prompt only if the prompt names its area (when it has one)."""
    area = {stem(w) for w in area_words(paths)}
    return not area or bool(area & set(_words(prompt)))


# Words that say where or how, not what a rule is about.
PLACEMENT_WORDS = {"put", "place", "keep", "go", "goes", "belong", "belongs", "live", "lives", "add", "create", "new",
                   "under", "into", "inside", "in", "on", "of", "for", "to", "and", "or", "not", "never", "always",
                   "only", "all", "any", "with", "from", "use", "must", "should", "file", "files", "folder", "directory",
                   "packages", "package", "apps", "app", "src", "lib", "libs", "source", "module", "modules"}


def topic_words(statement: str, triggers: Iterable[str], paths: Iterable[str]) -> set:
    """What a path-scoped rule is about: its statement and trigger words, minus its area, path
    fragments and placement words ("Put billing hooks in packages/billing/..." -> {"hook"})."""
    ignore = {stem(w) for w in area_words(paths) | PLACEMENT_WORDS}
    text = " ".join([re.sub(r"\S*/\S*", " ", statement)] + list(triggers))
    return {w for w in _words(text) if w not in ignore and not w.isdigit()}
