"""Cues: cheap deterministic signals that a prompt may carry durable project knowledge.

Only the label of a cue is ever stored (never the prompt text). The working agent decides
whether a cue becomes an Item (record) or not (dismiss); see docs/adr/0002.
"""
from __future__ import annotations

import re
from typing import Optional

MAX_PROMPT = 4000

REMEMBER = re.compile(r"\b(remember (that|this)|note that|keep in mind|for future reference|don'?t forget)\b", re.I)
TEMPORARY = re.compile(r"\b(until|for now|for the time being|this (week|sprint)|temporarily|till)\b", re.I)
RESTRICT = re.compile(r"\b(don'?t|do not|never|leave|avoid|hold off|freeze|no changes|stay away|not allowed)\b", re.I)
DECISION = re.compile(
    r"\b(from now on|going forward|from here on|(in|for) this (repo|repository|project|codebase)"
    r"|we (always|never|use|prefer|decided|agreed|chose|standardi[sz]ed? on|moved to|switched to|don'?t)"
    r"|let'?s (always|never|stick with|standardi[sz]e)"
    r"|(always|never) (use|run|edit|touch|commit|push|call|import|write|put|add|modify|change|delete)"
    r"|(don'?t|do not) (ever )?(use|edit|touch|commit|push|run|call|import|add|modify|change|delete)"
    r"|instead of|rather than|the (rule|convention|policy|standard) (is|here)|make sure (to|you) always)\b",
    re.I,
)
CORRECTION = re.compile(
    r"(^\s*(no|nope|wrong)\b[,.!]?|^\s*that'?s (wrong|not right|incorrect|not how)|^\s*actually[, ]"
    r"|\bi (already )?told you\b|\bas i said\b|\byou should have\b|\bthat'?s not how we\b|\bwe don'?t do that\b)",
    re.I,
)


def detect(prompt: str) -> Optional[str]:
    """Return a cue label ('remember', 'correction', 'temporary', 'decision') or None."""
    if not prompt or prompt.lstrip().startswith("/") or len(prompt) > MAX_PROMPT:
        return None
    if REMEMBER.search(prompt):
        return "remember"
    if CORRECTION.search(prompt):
        return "correction"
    if TEMPORARY.search(prompt) and RESTRICT.search(prompt):
        return "temporary"
    if DECISION.search(prompt):
        return "decision"
    return None
