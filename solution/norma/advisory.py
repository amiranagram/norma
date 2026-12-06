"""Advisories: a project procedure that keeps failing, with no recovery known yet (M9).

The failure observer (failures.py) journals failures per session and learns a lesson only from a verified
recovery. An advisory sits before that: after two distinct, verified, project-relevant failures of the same
procedure in the same scope, possibly in different sessions, Norma keeps one advisory so a fresh session hears
about it before it tries again. It is evidence, never a rule: it states what failed and how often, says that no
replacement is verified, and suggests a next step grounded in what was seen. It has no guard and cannot be
enforced, confirmed into a rule, or checked on commits. The same procedure later succeeding retires it; a
different procedure succeeding for the same task offers the usual lesson, which replaces it when recorded.

Kept (in .norma/local/failure-tally.json, local and gitignored): the command as journaled (withheld if it holds a
secret), its task words and area, and per failure an event id, the exit code, a cause label from a fixed list and
the time. Never output. What counts:
- a verified failure: a known non-zero exit of the task step itself, or the test runner's own verdict line;
- not a denied, interrupted or unexecuted command (no exit code), and not an ambiguous outcome;
- not a known transient (network, timeouts, rate limits, locks, full disk) or machine-specific failure (command
  not found, permission denied, killed by a signal);
- duplicate hook events for one run count once (the tool use id).
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional

THRESHOLD = 2
MACHINE_EXITS = {124, 126, 127, 130, 137, 139, 143}
TRANSIENT = re.compile(
    r"ETIMEDOUT|ECONNRESET|ECONNREFUSED|EAI_AGAIN|ENOTFOUND|Connection (?:refused|reset|timed out)|Could not resolve host|"
    r"Temporary failure in name resolution|Network is unreachable|timed? ?out|rate.?limit|Too Many Requests|\b(?:429|502|503|504)\b|"
    r"No space left on device|Resource temporarily unavailable|Text file busy|database is locked|\.lock\b|"
    r"another (?:process|instance)|SSL|certificate", re.I)
MACHINE = re.compile(r"command not found|: not found\b|Permission denied|Operation not permitted|EACCES|cannot execute|"
                     r"Killed\b|Segmentation fault|out of memory|MemoryError|on this machine|is not installed in |Executable doesn't exist|"
                     r"browserType\.launch", re.I)
# A cause label from a fixed list (never the text itself), and the next step it suggests.
CAUSES = [
    ("import-unresolved", re.compile(r"ModuleNotFoundError|No module named|ImportError|Cannot find module|"
                                     r"ERR_MODULE_NOT_FOUND|cannot find package", re.I),
     "an import could not be resolved, which usually means it ran from the wrong directory or without the project's "
     "own setup: check where and how the project says to run it before retrying"),
    ("path-missing", re.compile(r"No such file or directory|ENOENT|does not exist|not found", re.I),
     "a path it expected was missing: check the working directory and the paths in the project's run instructions"),
    ("setting-missing", re.compile(r"environment variable|is not set|KeyError: '[A-Z_]{3,}'|missing (?:required )?(?:config|setting)", re.I),
     "a required setting was missing: find where the project defines it (an example env file, the README) instead of retrying"),
    ("syntax", re.compile(r"SyntaxError|ParseError|Unexpected token", re.I),
     "the code or a file it reads did not parse: look at the first error it reports"),
    ("tests-failed", re.compile(r"AssertionError|\bFAILED\b|\d+ failed|failures?=\d+", re.I),
     "the run itself reported failing tests: read the first failing test before running it again"),
]
DEFAULT_STEP = "the cause was not recognisable from the exit alone: run it once more only to read its first error"
RUN_DOCS = ("Makefile", "package.json", "pyproject.toml", "tox.ini", "setup.cfg", "noxfile.py", "justfile", "Taskfile.yml",
            "README.md", "README.rst", "CONTRIBUTING.md", ".github/workflows")


def disqualified(code: Optional[int], text: str) -> Optional[str]:
    """Why a failure does not count toward an advisory, or None. Reads the output; keeps nothing of it."""
    if code is not None and code in MACHINE_EXITS:
        return "machine-specific"
    if TRANSIENT.search(text or ""):
        return "transient"
    if MACHINE.search(text or ""):
        return "machine-specific"
    return None


def cause(text: str) -> str:
    for label, pattern, _ in CAUSES:
        if pattern.search(text or ""):
            return label
    return "unknown"


def next_step(causes: List[str], root: Path) -> str:
    seen = [c for c in causes if c != "unknown"]
    label = max(set(seen), key=seen.count) if seen else "unknown"
    step = next((s for name, _, s in CAUSES if name == label), DEFAULT_STEP)
    docs = [d for d in RUN_DOCS if (Path(root) / d).exists()]
    if docs:
        step += f". This project describes how it runs things in: {', '.join(docs)}"
    return step


def first_word(cmd: str) -> str:
    step = cmd.split(" && ")[-1].split()
    return step[0] if step else ""


VALUE_FLAGS = {"--prefix", "-C", "--cwd", "--dir", "--directory", "--workspace", "-w", "--filter", "--project", "-p"}
RUNS = {"run", "run-script", "exec", "x"}


def _task_tokens(sig: Dict[str, Any]) -> List[str]:
    """The task step's own arguments: no program, flags, `run`, or a path that only names the package or folder
    it runs in (`--prefix packages/billing`). Script names (`test:unit`) and other paths (`tests/unit`) stay."""
    import shlex
    step = sig["cmd"].split(" && ")[-1]
    try:
        argv = shlex.split(step)
    except ValueError:
        argv = step.split()
    area = set(sig.get("area") or [])
    out: List[str] = []
    skip = False
    for token in argv[1:]:
        if skip:
            skip = False
            continue
        if token.startswith("-"):
            skip = token in VALUE_FLAGS
            continue
        if token in RUNS:
            continue
        if "/" in token:
            last = [w for w in re.findall(r"[a-z0-9]+", token.rstrip("/").rsplit("/", 1)[-1].lower()) if len(w) > 1]
            if last and set(last) <= area:
                continue
        out.append(token)
    return out


def procedure_key(sig: Dict[str, Any]) -> str:
    """One procedure in one scope: the program, its task arguments, and the area. `npm --prefix packages/billing
    test` and `cd packages/billing && npm test` are one procedure; `npm run test:unit` and `npm run
    test:integration` in the same package and folder are two."""
    return f"{first_word(sig['cmd'])} {' '.join(_task_tokens(sig))} | {','.join(sig['area'])}".strip()


def task_words(sig: Dict[str, Any]) -> set:
    """Words that say which task, beyond the generic task word: `integration` in `test:integration`."""
    from .failures import GOAL_WORDS
    words = {w for t in _task_tokens(sig) if "/" not in t for w in re.findall(r"[a-z0-9]+", t.lower()) if len(w) > 1}
    return words - GOAL_WORDS - set(sig.get("area") or [])


def same_procedure(advisory: Dict[str, Any], sig: Dict[str, Any]) -> bool:
    """The command is another run of the advised procedure (not merely the same kind of task)."""
    ev = advisory.get("evidence") or {}
    return sig["cmd"] == ev.get("procedure") or procedure_key(sig) == ev.get("key")


def same_goal(advisory: Dict[str, Any], sig: Dict[str, Any]) -> bool:
    """A different command could replace the advised one: same task and area (failures.same_task), and it names
    the same particular task (no `test:unit` for `test:integration`)."""
    from .failures import same_task
    ev = advisory.get("evidence") or {}
    failed = {"cmd": ev.get("procedure", ""), "goal": ev.get("goal", []), "area": ev.get("area", [])}
    return same_task(failed, sig) and task_words(failed) == task_words(sig)


def text(item: Dict[str, Any], root: Path) -> str:
    ev = item["evidence"]
    where = f" in {', '.join(ev['area'])}" if ev.get("area") else ""
    exits = sorted({e for e in ev.get("exits", []) if e is not None})
    exit_part = (f"exit {exits[0]}" + (" each time" if len(ev.get("exits", [])) > 1 else "")) if len(exits) == 1 else \
        ("exits " + ", ".join(map(str, exits)) if exits else "the test runner reported failure")
    sessions = ev.get("sessions", 1)
    return (f"Norma advisory ({item['id']}): `{ev['procedure']}`{where} has failed {ev['failures']} times "
            f"({exit_part}; {sessions} session{'s' if sessions != 1 else ''}, {ev['first']} to {ev['last']}). "
            f"No replacement procedure is verified yet. Suggested next step: {next_step(ev.get('causes', []), root)}. "
            f"Run a candidate as a plain command (no pipe, no `; echo $?`) so its result can be verified. "
            f"If it works unchanged, this advisory is retired; if another command works for the same task, Norma "
            f"offers that as a lesson. The user can dismiss it with `norma forget {item['id']}`.")
