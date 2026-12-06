"""Guards: deterministic matching of an Action against an enforceable Item. Pure apart from paths.

An Action is a tool call in normal form: the simple commands it runs (argv, with `sh script` and
`./script` reduced to the script's project-relative path, and `sh -c '...'` unwrapped) and the
project files it writes (edit tools, redirections, tee, cp/mv/rm/touch, sed -i, dd of=, git
checkout/restore --). Bash parsing is best-effort; edit tools are exact.

Only an active Item with a guard that the user stated or confirmed is enforceable. Observed
lessons stay advisory. Exceptions are active Items that narrow the guarded Item: an action whose
every match is covered by an exception's scope (commands or paths) is allowed.
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import shlex
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .scope import glob_match

EDIT_TOOLS = {"Write": "file_path", "Edit": "file_path", "MultiEdit": "file_path", "NotebookEdit": "notebook_path"}
SHELLS = {"sh", "bash", "zsh", "dash", "ksh"}
PREFIXES = {"sudo", "command", "exec", "time", "nohup", "env", "nice", "builtin"}
ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
SEPARATORS = {";", "&&", "||", "|", "&", "(", ")", "|&", ";;", ";&"}
WRITE_REDIRECTS = {">", ">>", ">|", "&>", "&>>", ">&", "<>"}
READ_REDIRECTS = {"<", "<<", "<<<", "<&"}
MAX_DEPTH = 3


def _tokens(command: str) -> List[str]:
    text = command.replace("\\\n", " ").replace("\n", " ; ")
    lex = shlex.shlex(text, posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    try:
        return list(lex)
    except ValueError:
        return text.split()


def _rel(path: str, cwd: Path, root: Path) -> Optional[str]:
    if not path or path.startswith("~") or path.startswith("$"):
        return None
    p = Path(os.path.normpath(str(cwd / path)))
    try:
        return p.relative_to(Path(os.path.normpath(str(root)))).as_posix()
    except ValueError:
        return None


def _operands(args: List[str]) -> List[str]:
    out, plain = [], False
    for a in args:
        if a == "--" and not plain:
            plain = True
        elif plain or not a.startswith("-"):
            out.append(a)
    return out


def _writes_of(argv: List[str]) -> List[str]:
    verb, args = os.path.basename(argv[0]), argv[1:]
    ops = _operands(args)
    if verb == "tee" or verb in ("rm", "touch", "truncate", "shred", "unlink", "mv"):
        return ops
    if verb in ("cp", "install", "ln", "rsync"):
        return ops[-1:]
    if verb in ("sed", "perl", "gsed") and any(a.startswith("-i") or a.startswith("--in-place") for a in args):
        scripted = any(a in ("-e", "--expression", "-f") for a in args)
        return ops if scripted else ops[1:]
    if verb == "dd":
        return [a[3:] for a in args if a.startswith("of=")]
    if verb == "git" and args[:1] in (["checkout"], ["restore"]) and "--" in args:
        return args[args.index("--") + 1:]
    return []


def _simple_commands(command: str, cwd: Path, root: Path, depth: int = 0) -> Tuple[List[List[str]], List[str]]:
    commands: List[List[str]] = []
    writes: List[str] = []
    segment: List[str] = []

    def flush() -> None:
        nonlocal cwd
        argv, targets, i = [], [], 0
        while i < len(segment):
            t = segment[i]
            if t in WRITE_REDIRECTS or t in READ_REDIRECTS:
                target = segment[i + 1] if i + 1 < len(segment) else ""
                if t in WRITE_REDIRECTS and target and not target.isdigit() and target != "-":
                    targets.append(target)
                if argv and argv[-1].isdigit():
                    argv.pop()  # the fd number of `2>`
                i += 2
                continue
            argv.append(t)
            i += 1
        segment.clear()
        writes.extend(w for w in (_rel(t, cwd, root) for t in targets) if w)
        while argv and (ASSIGN.match(argv[0]) or argv[0] in PREFIXES):
            argv = argv[1:]
        if not argv:
            return
        if argv[0] == "cd":
            dest = next((a for a in argv[1:] if not a.startswith("-")), None)
            if dest and not dest.startswith("~") and not dest.startswith("$"):
                cwd = Path(os.path.normpath(str(cwd / dest)))
            return
        if os.path.basename(argv[0]) in SHELLS and len(argv) > 1:
            if argv[1] == "-c" and len(argv) > 2 and depth < MAX_DEPTH:
                c, w = _simple_commands(argv[2], cwd, root, depth + 1)
                commands.extend(c)
                writes.extend(w)
                return
            if not argv[1].startswith("-"):
                argv = argv[1:]
        if "/" in argv[0]:
            argv = [_rel(argv[0], cwd, root) or argv[0]] + argv[1:]
        commands.append(argv)
        writes.extend(w for w in (_rel(t, cwd, root) for t in _writes_of(argv)) if w)

    for tok in _tokens(command):
        if tok in SEPARATORS:
            flush()
        else:
            segment.append(tok)
    flush()
    return commands, writes


def action(tool_name: str, tool_input: Dict[str, Any], cwd: Any, root: Path) -> Optional[Dict[str, Any]]:
    """The Action a tool call performs, or None for tools that neither run commands nor write files."""
    root = Path(root)
    base = Path(str(cwd)) if cwd and Path(str(cwd)).is_absolute() else root
    if tool_name in EDIT_TOOLS:
        target = str(tool_input.get(EDIT_TOOLS[tool_name]) or "")
        rel = _rel(target, base, root) if target else None
        act = {"kind": "edit", "commands": [], "writes": [rel] if rel else []}
    elif tool_name == "Bash":
        commands, writes = _simple_commands(str(tool_input.get("command") or ""), base, root)
        act = {"kind": "command", "commands": commands, "writes": sorted(set(writes))}
    else:
        return None
    act["key"] = hashlib.sha1(json.dumps([act["commands"], act["writes"]]).encode()).hexdigest()[:12]
    return act


def pattern_argv(pattern: str, root: Path) -> List[str]:
    commands, _ = _simple_commands(pattern, Path(root), Path(root))
    argv = commands[0] if commands else []
    return argv[:-1] if argv and argv[-1] == "*" else argv


def _argv_matches(pat: List[str], argv: List[str]) -> bool:
    return bool(pat) and len(argv) >= len(pat) and all(fnmatch.fnmatchcase(a, p) for a, p in zip(argv, pat))


def command_matches(patterns: List[str], act: Dict[str, Any], root: Path) -> bool:
    """Any of the action's simple commands starts with a pattern, both normalised the same way."""
    return any(_argv_matches(pattern_argv(p, root), argv) for p in patterns for argv in act["commands"])


def hits(guard: Dict[str, Any], act: Dict[str, Any], root: Path) -> List[Tuple[str, Any]]:
    """What in the action the guard catches: ("command", argv) and ("path", rel) pairs."""
    found: List[Tuple[str, Any]] = []
    for pattern in guard.get("commands") or []:
        pat = pattern_argv(pattern, root)
        found += [("command", argv) for argv in act["commands"] if _argv_matches(pat, argv)]
    for glob in guard.get("paths") or []:
        found += [("path", w) for w in act["writes"] if glob_match(glob, w)]
    return found


def covered(hit: Tuple[str, Any], exception: Dict[str, Any], root: Path) -> bool:
    scope = exception.get("scope") or {}
    if hit[0] == "command":
        return any(_argv_matches(pattern_argv(p, root), hit[1]) for p in scope.get("commands") or [])
    return any(glob_match(g, hit[1]) for g in scope.get("paths") or [])


def enforceable(item: Dict[str, Any]) -> bool:
    """Active, carries a guard, and the user stated or confirmed it. Observed lessons never guard."""
    return (item.get("status") == "active" and bool(item.get("guard"))
            and ((item.get("source") or {}).get("speaker") != "observed" or bool(item.get("confirmed"))))


def uncovered(item: Dict[str, Any], items: List[Dict[str, Any]], act: Dict[str, Any], root: Path) -> List[Tuple[str, Any]]:
    """What in the action the item's guard catches and none of its exceptions covers. The caller has
    established that the item is in force, so its active exceptions are in force too."""
    exceptions = [e for e in items if e.get("status") == "active" and e.get("narrows") == item["id"]]
    return [h for h in hits(item["guard"], act, root) if not any(covered(h, e, root) for e in exceptions)]


def violations(items: List[Dict[str, Any]], act: Dict[str, Any], root: Path) -> List[Dict[str, Any]]:
    """Enforceable items the action breaks, after subtracting their exceptions."""
    from .items import orphaned, suspended
    return [item for item in items if enforceable(item) and not orphaned(item, items) and not suspended(item, items)
            and uncovered(item, items, act, root)]
