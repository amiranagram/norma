"""Is a narrower rule an exception the user made, or a revision Claude narrowed?

Found in the M6.1 evaluation (LONG final2 t3): told "Change of plan from Dana: the wrapper key is
"result" … Update the existing endpoints", Claude answered `needs_decision` with `narrows`; refused for
the same scope, it retried with `services/api/app.py` and the old rule stayed active beside the new one.

An exception therefore needs the user's own words: in the turn that raised the decision or a later
one, the user limited it ("only", "except", "just for" …) and named where or for whom, with a word the
parent's scope does not already have. A path Claude chose on retry is not that.

Nothing the user wrote is stored. Per turn the session ledger keeps whether it limited something, and
salted hashes of its words and of the parts of any path it names, only if it limited something.
"""
from __future__ import annotations

import hashlib
import re
from typing import Any, Dict, Iterable, List, Set

LIMIT = re.compile(r"\b(only|just for|just in|just the|except|exception|excluding|apart from|other than|but not|"
                   r"limited to|restricted to|solely|exclusively|leave the rest|the rest keep|others keep|"
                   r"other files keep|everywhere else|(?:is|are) (?:fine|allowed|ok|okay)|may always|can always|"
                   r"(?:is|are) exempt)\b", re.I)
PATHLIKE = re.compile(r"[\w.-]*/[\w./*-]*|[\w-]+\.[a-z]{1,5}\b")
MAX_TURNS = 12


def limits(text: str) -> bool:
    return bool(LIMIT.search(text or ""))


def _parts(token: str) -> Set[str]:
    out: Set[str] = set()
    for seg in token.lower().strip("/").split("/"):
        if not seg or any(ch in seg for ch in "*?{["):
            continue
        out.add(seg)
        out.update(w for w in re.findall(r"[a-z0-9]+", seg) if len(w) > 1)
    return out


def _words(text: str) -> Set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 1}


def place_words(text: str) -> Set[str]:
    """Words that can name an exception's place or audience: every word of a limiting turn, and the parts
    of every path-like token. (Only the limiting sentence was too little: "Dry runs are fine: … --dry-run
    may always be run directly. Remember that exception.")"""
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


def digest(word: str, salt: str) -> str:
    return hashlib.sha256((salt + "\0" + word).encode()).hexdigest()[:16]


def turn_evidence(text: str, salt: str) -> Dict[str, Any]:
    return {"limited": limits(text), "h": sorted({digest(w, salt) for w in place_words(text) if limits(text)})}


def supported(turns: Iterable[Dict[str, Any]], scope: Dict[str, Any], parent_scope: Dict[str, Any], salt: str) -> bool:
    """Did one of these turns limit the knowledge and name a place or audience of `scope` that
    `parent_scope` does not already have?"""
    distinct = scope_words(scope) - scope_words(parent_scope)
    wanted = {digest(w, salt) for w in distinct}
    return any(t.get("limited") and wanted & set(t.get("h", [])) for t in turns)


def keep(turns: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return turns[-MAX_TURNS:]
