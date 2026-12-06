"""Is a narrower rule an exception the user made, or a revision Claude narrowed?

Found in the M6.1 evaluation (LONG final2 t3): told "Change of plan from Dana: the wrapper key is
"result" … Update the existing endpoints", Claude answered `needs_decision` with `narrows`; refused for
the same scope, it retried with `services/api/app.py` and the old rule stayed active beside the new one.

An exception therefore needs the user's own words: in the turn that raised the decision or a later
one, the user limited it ("only", "except", "just for", "dry runs are fine" …) and named where, which
command or for whom, with a word the parent's scope does not already have. A path Claude chose on
retry is not that.

Nothing the user wrote is stored, not even as hashes. The session ledger keeps the transcript's path
and, for a pending decision, the id of the prompt that raised it. The
user's turns are read from the transcript (read-only) only when an exception is being recorded; turns
in which the user asked not to remember anything, or for no file writes, are not evidence.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

LIMIT = re.compile(r"\b(only|just for|just in|just the|except|exception|excluding|apart from|other than|but not|"
                   r"limited to|restricted to|solely|exclusively|leave the rest|the rest keep|others keep|"
                   r"other files keep|everywhere else|(?:is|are) (?:fine|allowed|ok|okay)|may always|can always|"
                   r"(?:is|are) exempt|can still|may still|still be (?:edited|changed|updated|touched)|still allowed|stays? editable|"
                   r"(?:is|are) fine to (?:edit|change|update|touch))\b", re.I)
PATHLIKE = re.compile(r"[\w.-]*/[\w./*-]*|[\w-]+\.[a-z]{1,5}\b")
TRANSCRIPT_TAIL = 2_000_000


def limits(text: str) -> bool:
    return bool(LIMIT.search(text or ""))


def _parts(token: str) -> Set[str]:
    out: Set[str] = set()
    for seg in token.lower().strip("/").split("/"):
        if not seg:
            continue
        if any(ch in seg for ch in "*?{["):  # README*, *.sql, {a,b}.md: the literal words still name the place
            out.update(w for w in re.findall(r"[a-z0-9]+", seg) if len(w) > 1)
            continue
        out.add(seg)
        out.update(w for w in re.findall(r"[a-z0-9]+", seg) if len(w) > 1)
    return out


def _words(text: str) -> Set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 1}


def place_words(text: str) -> Set[str]:
    words = _words(text or "")
    for token in PATHLIKE.findall(text or ""):
        words |= _parts(token)
    return words


def scope_words(scope: Dict[str, Any]) -> Set[str]:
    words: Set[str] = set()
    for p in (scope or {}).get("paths", []) or []:
        words |= _parts(p)
    for t in ((scope or {}).get("tasks") or {}).get("triggers", []) or []:
        words |= _words(t)
    for c in (scope or {}).get("commands", []) or []:
        for token in str(c).split():
            words |= _parts(token) | _words(token)
    return words


def supported(turns: Iterable[str], scope: Dict[str, Any], parent_scope: Dict[str, Any]) -> bool:
    """Did one of these user turns limit the knowledge and name a place, command or audience of `scope`
    that `parent_scope` does not already have?"""
    distinct = scope_words(scope) - scope_words(parent_scope)
    return any(limits(t) and distinct & place_words(t) for t in turns)


GLOB = "*?[{"
WIDER = re.compile(r"\*|\b(any|anything|all|every|each|whatever|whose names?|start(?:s|ing)? with|begin(?:s|ning)? with|"
                   r"prefixed|family|variants|such as|e\.g\.|for example)\b", re.I)


def wider_than_said(turns: Iterable[str], scope: Dict[str, Any], parent_scope: Dict[str, Any]) -> Optional[Tuple[str, str]]:
    """(pattern, file) when an exception's wildcard is wider than what the user said: the turns that make it an
    exception name one file the pattern matches ("Only migrations/legacy/README.md is exempt") and nothing that
    asks for more ("anything starting with README", "README*"). A file named without its folder is read in the
    pattern's folder."""
    from .scope import glob_match
    distinct = scope_words(scope) - scope_words(parent_scope)
    said = [t for t in turns if limits(t) and distinct & place_words(t)]
    if not said or any(WIDER.search(t) for t in said):
        return None
    for pattern in (scope or {}).get("paths", []) or []:
        if not any(ch in pattern for ch in GLOB):
            continue
        folder = pattern.rsplit("/", 1)[0] + "/" if "/" in pattern and not any(ch in pattern.rsplit("/", 1)[0] for ch in GLOB) else ""
        for text in said:
            for token in PATHLIKE.findall(text):
                token = token.rstrip(".,;:)")
                if not token or token.endswith("/") or any(ch in token for ch in GLOB):
                    continue
                named = token if "/" in token else folder + token
                if glob_match(pattern, named):
                    return pattern, named
    return None


def singular_reference(turns: Iterable[str], scope: Dict[str, Any], parent_scope: Dict[str, Any],
                       root: Path) -> Optional[Tuple[str, List[str]]]:
    """(the exception's path, the files it can mean) when the user referred to one file without naming it ("the
    README in there", "its README") and nothing asks for more. The files are those in the pattern's folder named
    that word, with or without one extension (README, README.md, readme.rst; not README.backfill.sql)."""
    distinct = scope_words(scope) - scope_words(parent_scope)
    said = [t for t in turns if limits(t) and distinct & place_words(t)]
    if not said or any(WIDER.search(t) for t in said):
        return None
    for path in (scope or {}).get("paths", []) or []:
        folder, _, name = path.rpartition("/")
        if any(ch in folder for ch in GLOB):
            continue
        for word in sorted(_parts(name) - scope_words(parent_scope)):  # words of the file name, not of tasks or folders
            if len(word) < 3 or "." in word:
                continue
            ref = re.compile(r"\b(?:the|its|their|that|this)\s+(?:only\s+|one\s+)?" + re.escape(word) + r"(?![\w.-])", re.I)
            if not any(ref.search(t) for t in said):
                continue
            if any(re.search(r"(?<![\w/.-])" + re.escape(word) + r"\.[a-z0-9]{1,8}\b", t, re.I) for t in said):
                continue  # the user named the file itself (README.md): that is not a reference to resolve
            base = root / folder if folder else root
            try:
                names = sorted(n for n in os.listdir(base) if (base / n).is_file())
            except OSError:
                names = []
            files = [f"{folder}/{n}" if folder else n for n in names
                     if n.lower() == word or (n.count(".") >= 1 and n.lower().rsplit(".", 1)[0] == word)]
            if files != [path]:
                return path, files
    return None


def user_turns(transcript: Optional[str]) -> List[Tuple[str, str]]:
    """(prompt id, text) of the person's typed turns, oldest first, read from the transcript; nothing is kept."""
    if not transcript:
        return []
    path = Path(transcript)
    try:
        with open(path, "rb") as f:
            f.seek(max(0, path.stat().st_size - TRANSCRIPT_TAIL))
            lines = f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return []
    out: List[Tuple[str, str]] = []
    seen: Set[str] = set()
    for line in lines:
        if '"promptId"' not in line:
            continue
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("type") != "user" or d.get("isMeta") or not d.get("promptId"):
            continue
        content = (d.get("message") or {}).get("content")
        if isinstance(content, list):
            content = "\n".join(c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text")
        if not isinstance(content, str) or not content or content.lstrip().startswith("<"):
            continue
        if d["promptId"] in seen:
            continue
        seen.add(d["promptId"])
        out.append((d["promptId"], content))
    return out
