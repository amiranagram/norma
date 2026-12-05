"""Learning from failure: a failed command, then a different command that succeeds for the same task.

Only metadata is kept about a failure, in the session ledger: the command line (if it holds no
secret), the task words it carries ("test", "build", script names) and the project areas it
names ("billing"). Output is never kept. A later success pairs with it when it serves the same
task in a compatible area:
- the same command succeeding is a retry of a transient failure, so nothing is learned;
- a different command is a verified recovery, which Claude is asked (once) to judge and record;
- failures with no recovery stay pending in the session ledger and never become knowledge.
Inspection commands (cat, ls, grep, git ...) are neither failures nor recoveries.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from .scope import GENERIC_SEGMENTS, SEGMENT, _argv
from .secrets import SKIP_DIRS

GOAL_WORDS = {"test", "tests", "spec", "e2e", "build", "compile", "bundle", "lint", "typecheck", "check", "format", "fmt",
              "release", "publish", "deploy", "migrate", "migration", "seed", "start", "serve", "dev", "install",
              "bootstrap", "setup", "generate", "codegen", "bench", "package", "sync", "upload", "download", "run"}
INSPECT = {"cat", "ls", "grep", "rg", "ag", "find", "fd", "head", "tail", "echo", "printf", "pwd", "which", "type", "wc",
           "less", "more", "file", "stat", "tree", "env", "printenv", "awk", "sort", "uniq", "cut", "diff", "du", "df",
           "jq", "date", "whoami", "id", "uname", "sleep", "true", "false", "git", "gh", "man", "history", "readlink",
           "realpath", "basename", "dirname", "sed", "tr", "xargs", "column", "nl", "od", "xxd", "hexdump", "test", "[",
           "precedent", "cd", "export", "set", "source", "."}
RUNNER_ONLY = {"npm", "pnpm", "yarn", "npx", "bun", "make", "node", "python", "python3", "pip", "uv", "go", "cargo",
               "sh", "bash", "zsh", "deno", "gradle", "mvn", "dotnet", "ruby", "bundle", "rake", "php", "composer"}
MAX_PENDING = 20
EXIT = re.compile(r"^Exit code (\d+)")


def _words(token: str) -> List[str]:
    return [w for w in re.findall(r"[a-z0-9]+", token.lower()) if len(w) > 1]


def _dir_names(root: Path, depth: int = 3) -> Set[str]:
    names: Set[str] = set()
    base = len(root.parts)
    for dirpath, dirnames, _ in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        if len(Path(dirpath).parts) - base >= depth:
            dirnames[:] = []
        names.update(w for d in dirnames for w in _words(d))
    return names - GENERIC_SEGMENTS - GOAL_WORDS


SPLIT = re.compile(r"(&&|\|\||;|\||\n)")
REDIRECT = re.compile(r"\s*(?:\d?>&\d|\d?>\s*/dev/null)")
MASKED = re.compile(r"^(?P<body>.+?)\s*;\s*echo\s+(?P<q>[\"']?)(?P<label>[^\"'$;]*)\$\?(?P=q)\s*$", re.S)


def unmask(command: str, stdout: str) -> Optional[tuple]:
    """`cmd; echo "exit=$?"` always exits 0: recover cmd and its real exit code from the output."""
    m = MASKED.match(command.strip())
    if not m:
        return None
    label = re.escape(m.group("label").strip())
    hits = re.findall(label + r"\s*(\d+)\s*$", stdout or "", re.M)
    return (m.group("body"), int(hits[-1])) if hits else None


def signature(command: str, root: Path) -> Optional[Dict[str, Any]]:
    """What task a command serves and where, or None for commands that are not task runs.

    "cmd" is the task step itself (a leading `cd` plus the segment carrying the task, without
    redirections, with the project root made relative); "verified" says whether the command's exit
    status is that step's own (it is last, or only `&&` follows it: not piped, not `;`-chained).
    """
    root = Path(root)
    parts = SPLIT.split(command)
    texts, seps = parts[0::2], parts[1::2] + [""]
    dirs = _dir_names(root)
    goal: Set[str] = set()
    area: Set[str] = set()
    last_goal, cd_text = None, None
    for n, text in enumerate(texts):
        argv = _argv(text)
        if not argv:
            continue
        if argv[0] == "cd":
            area.update(w for token in argv[1:] for w in _words(token) if w in dirs)
            if last_goal is None:
                cd_text = text.strip()
            continue
        if os.path.basename(argv[0]) in INSPECT:
            continue
        found: Set[str] = set()
        for token in argv:
            if token.startswith("-") and "=" not in token:
                continue
            words = _words(token)
            found.update("test" if w in ("tests", "spec") else w for w in words if w in GOAL_WORDS and w != "run")
            area.update(w for w in words if w in dirs)
            if ("/" in token or re.search(r"\.(sh|js|mjs|ts|py)$", token)) and os.path.basename(token) not in RUNNER_ONLY:
                found.update(w for w in _words(re.sub(r"\.\w+$", "", os.path.basename(token))) if w not in dirs)
        if found:
            goal |= found
            last_goal = n
    if not goal or last_goal is None:
        return None
    step = REDIRECT.sub("", texts[last_goal]).strip()
    if cd_text:
        step = REDIRECT.sub("", cd_text) + " && " + step
    for prefix in (str(root) + "/", str(root)):
        step = step.replace(prefix, "" if prefix.endswith("/") else ".")
    step = re.sub(r"^cd \.? && ", "", " ".join(step.split()))
    verified = all(sep in ("&&", "") for sep in seps[last_goal:])
    return {"cmd": step[:200], "goal": sorted(goal), "area": sorted(area), "verified": verified}


def exit_code(error: str) -> Optional[int]:
    m = EXIT.match(error or "")
    return int(m.group(1)) if m else None


def same_task(failure: Dict[str, Any], success: Dict[str, Any]) -> bool:
    if not set(failure["goal"]) & set(success["goal"]):
        return False
    fa, sa = set(failure["area"]), set(success["area"])
    return not fa or not sa or bool(fa & sa)
