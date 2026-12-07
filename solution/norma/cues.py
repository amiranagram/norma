"""Cues: cheap deterministic signals that a prompt may carry durable project knowledge.

Only the label of a cue is ever stored (never the prompt text). The working agent decides
whether a cue becomes an Item (record) or not (dismiss).
"""
from __future__ import annotations

import re
from typing import Optional

MAX_PROMPT = 4000

REMEMBER = re.compile(r"\b(remember (that|this)|note that|keep in mind|for future reference|don'?t forget)\b", re.I)
TEMPORARY = re.compile(r"\b(until|for now|for the time being|this (week|sprint)|temporarily|till)\b", re.I)
RESTRICT = re.compile(r"\b(don'?t|do not|never|leave|avoid|hold off|freeze|no changes|stay away|not allowed)\b"
                      r"|\b(every|all|each)\b[^.;]{0,60}\bmust\b", re.I)
DECISION = re.compile(
    r"\b(from now on|going forward|from here on|(in|for) this (repo|repository|project|codebase)"
    r"|we (always|never|use|prefer|decided|agreed|chose|standardi[sz]ed? on|moved to|switched to|don'?t)"
    # how the team does a task: "we run migrations with scripts/migrate.sh"
    r"|(?<!can )(?<!could )(?<!should )(?<!shall )(?<!do )(?<!how )(?<!if )"
    r"we (run|deploy|build|release|ship|format|lint|install|migrate|publish|version|test) \w[\w -]{0,40}? (with|using|through|via)\b"
    r"|, never by\b"
    # a decision attributed to a named person: "Dana decided ..."
    r"|(?-i:\b[A-Z][a-z]+) (decided|agreed|chose|ruled)\b"
    # a switch or a change of mind: "We moved from black to ruff format", "Lena changed it: ..."
    r"|\bwe (moved|switched|migrated|changed|went) (over |our |the )?(\w+ ){0,2}from\b|\bchange of plan\b"
    r"|\b(one |an |the only )?exception to\b|\b(is|are) the exception\b"
    r"|(?-i:\b[A-Z][a-z]+)(\'s| has)? changed (it|her mind|his mind|their mind|the rule)\b"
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


DECLINE = re.compile(
    r"\b((don'?t|do not|never|no need to|not) (remember|record|memori[sz]e|note|save|store|keep|log) (this|that|it|any of (this|that|it))"
    r"|off the record|(don'?t|do not) (make|turn) (this|that|it) (into )?an? (rule|convention|note|memory)"
    r"|not (something|anything) to (remember|record))\b", re.I)
_NEG = r"(don'?t|do not|never|without|no need to)"
_WRITE = r"(writ(e|ing)|creat(e|ing)|sav(e|ing)|modify(ing)?|chang(e|ing)|add(ing)?|touch(ing)?|edit(ing)?|delet(e|ing))"
NO_WRITES = re.compile(
    r"\b(" + _NEG + r" " + _WRITE + r"(( or| and|,) " + _WRITE + r")* (any|a single|anything)( \w+)? ?(files?|to disk|on disk)"
    r"|" + _NEG + r" (writ(e|ing)|sav(e|ing)) anything"
    r"|no (file )?(writes|file changes|changes to (any )?files)|read[- ]only|make no (file )?changes)\b", re.I)


def hold(prompt: str) -> Optional[str]:
    """'declined' (the user asked not to remember this), 'no-writes' (no file writes at all), or None.

    A request to leave code untouched is not a hold: recording knowledge is not a change to code.
    """
    if not prompt or len(prompt) > MAX_PROMPT:
        return None
    if DECLINE.search(prompt):
        return "declined"
    if NO_WRITES.search(prompt):
        return "no-writes"
    return None


# A sentence that only bounds the request at hand ("Do not run anything else."), unless it also says it lasts.
ONE_OFF = re.compile(r"\b(anything|nothing) else\b|\b(any )?other (commands?|files?|changes|tests|steps)\b"
                     r"|\b(this|that) time\b|\b(for|in) this (task|request|turn|session|change|run|one)\b|\bright now\b"
                     r"|\bbeyond (this|that)\b", re.I)
LASTING = re.compile(r"\b(from now on|going forward|from here on|always|ever|every ?time|whenever|in (this|the) "
                     r"(repo|repository|project|codebase)|until|for now|for the time being|temporarily)\b", re.I)
SENTENCE = re.compile(r"(?<=[.!?;])\s+|\n+")


def _lasting_part(prompt: str) -> str:
    """The prompt without its sentences that only bound the current request."""
    return " ".join(s for s in SENTENCE.split(prompt) if not ONE_OFF.search(s) or LASTING.search(s))


def detect(prompt: str) -> Optional[str]:
    """Return a cue label ('remember', 'correction', 'temporary', 'decision') or None."""
    if not prompt or prompt.lstrip().startswith("/") or len(prompt) > MAX_PROMPT:
        return None
    if REMEMBER.search(prompt):
        return "remember"
    if CORRECTION.search(prompt):
        return "correction"
    lasting = _lasting_part(prompt)
    if TEMPORARY.search(lasting) and RESTRICT.search(lasting):
        return "temporary"
    if DECISION.search(lasting):
        return "decision"
    return None


COMMIT_CHECK = re.compile(r"\b(check|run|test|verify|enforce|validate|apply)\b[^.?!]{0,40}\bcommits?\b|"
                          r"\bcommits?\b[^.?!]{0,40}\b(checked|enforced|validated|break|broke|breaks|violate[sd]?)\b|"
                          r"\b(staged|commit[- ]time|pre-?commit) check\b", re.I)
PAST_COMMITS = re.compile(r"\b(did|last|previous|earlier|yesterday|already|HEAD|history|past|existing|recent)\b|"
                          r"\b[0-9a-f]{7,40}\b", re.I)
FUTURE_COMMITS = re.compile(r"\b(from now on|going forward|future|every (new )?commit|each commit|also|too|as well|"
                            r"staged check|commit[- ]time check|pre-?commit|enforced on|turn on|enable)\b", re.I)


def commit_check(prompt: str) -> Optional[str]:
    """'future' (check commits against a rule from now on), 'past' (inspect commits that exist), 'unclear', or None."""
    if not prompt or len(prompt) > MAX_PROMPT or not COMMIT_CHECK.search(prompt):
        return None
    past, future = bool(PAST_COMMITS.search(prompt)), bool(FUTURE_COMMITS.search(prompt))
    return "future" if future and not past else "past" if past and not future else "unclear"
