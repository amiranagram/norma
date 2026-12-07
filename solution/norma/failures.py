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
from typing import Any, Dict, List, Optional, Set, Tuple

from .scope import GENERIC_SEGMENTS, _argv
from .secrets import SKIP_DIRS

GOAL_WORDS = {"test", "tests", "spec", "e2e", "build", "compile", "bundle", "lint", "typecheck", "check", "format", "fmt",
              "release", "publish", "deploy", "migrate", "migration", "seed", "start", "serve", "dev", "install",
              "bootstrap", "setup", "generate", "codegen", "bench", "package", "sync", "upload", "download", "run"}
INSPECT = {"cat", "ls", "grep", "rg", "ag", "find", "fd", "head", "tail", "echo", "printf", "pwd", "which", "type", "wc",
           "less", "more", "file", "stat", "tree", "env", "printenv", "awk", "sort", "uniq", "cut", "diff", "du", "df",
           "jq", "date", "whoami", "id", "uname", "sleep", "true", "false", "git", "gh", "man", "history", "readlink",
           "realpath", "basename", "dirname", "sed", "tr", "xargs", "column", "nl", "od", "xxd", "hexdump", "test", "[",
           "norma", "cd", "export", "set", "source", ".", "tee"}  # tee copies output: `npm test | tee test.log` is npm's run
RUNNER_ONLY = {"npm", "pnpm", "yarn", "npx", "bun", "make", "node", "python", "python3", "pip", "uv", "go", "cargo",
               "sh", "bash", "zsh", "deno", "gradle", "mvn", "dotnet", "ruby", "bundle", "rake", "php", "composer"}
# Tools whose name says the task (`python3 -m unittest`, `npx jest`).
TOOL_GOALS = {"unittest": "test", "pytest": "test", "nose2": "test", "tox": "test", "nox": "test", "jest": "test",
              "vitest": "test", "mocha": "test", "jasmine": "test", "ava": "test", "rspec": "test", "phpunit": "test",
              "playwright": "test", "cypress": "test", "eslint": "lint", "flake8": "lint", "pylint": "lint",
              "ruff": "lint", "stylelint": "lint", "mypy": "typecheck", "pyright": "typecheck", "tsc": "typecheck",
              "prettier": "format", "black": "format", "isort": "format", "webpack": "build", "vite": "build",
              "alembic": "migrate"}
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


# Anything that can end the shell before the echo, or run the step in the background, makes the
# marker unreliable: the last line might then be the command's own output.
SKIPS_ECHO = re.compile(r"(^|[\s;&|(`])(exit|exec|return|kill|trap|wait|disown|nohup|setsid)\b|set\s+-[a-z]*e"
                        r"|(?<![&>|])&(?![&>])|\$\(|`")
MAX_TRUSTED_OUTPUT = 20000

# `<test runner> | tail [-n N]`: the pipe's status is tail's, but tail keeps the runner's own last line, which
# for unittest and pytest is its verdict.
TAIL = re.compile(r"^(?P<body>[^|;&`$()]*?(?:&&[^|;&`$()]*?)*)\s*\|\s*tail(?:\s+-n\s*\d+|\s+-\d+)?\s*$", re.S)
# Leading assignments (`PYTHONPATH=src python3 -m unittest`) do not change which runner reports.
RUNNER = re.compile(r"(?:^|&&)\s*(?:[A-Za-z_][A-Za-z0-9_]*=(?:'[^']*'|\"[^\"]*\"|[^\s'\"]*)\s+)*"
                    r"(?:python(?:3(?:\.\d+)?)?\s+-m\s+(?P<mod>unittest|pytest)|(?P<bin>pytest))\b(?!\S)")
# What the runners print last. unittest: "Ran N test(s) in Xs", a blank line, then the verdict. pytest: one
# summary line of counts, with `=` bars unless -q.
UNITTEST_RAN = re.compile(r"^Ran (?P<n>\d+) tests? in [\d.]+s$")
UNITTEST_VERDICT = re.compile(r"^(?P<word>OK|FAILED)(?: \((?P<counts>[a-z_ ]+=\d+(?:, [a-z_ ]+=\d+)*)\))?$|^(?P<none>NO TESTS RAN)$")
PYTEST_WORDS = {"passed", "failed", "error", "errors", "skipped", "deselected", "xfailed", "xpassed", "warning",
                "warnings", "rerun"}
PYTEST_SUMMARY = re.compile(r"^(?:=+ )?(?P<summary>no tests ran|\d+ [a-z]+(?:, \d+ [a-z]+)*) in [\d.]+s(?: \([\d:]+\))?(?: =+)?$")


def _tail_pipe(command: str) -> Optional[str]:
    """The runner step of `<cd ... &&> <step> [2>&1] | tail [-n N]`, or None (no other pipes, separators, subshells)."""
    t = TAIL.match(command.strip().replace("2>&1", "\x00"))
    return t.group("body").replace("\x00", "2>&1").strip() if t else None


def _runner_verdict(body: str, text: str) -> Optional[str]:
    """The runner's own verdict on a unittest or pytest run, from the lines tail kept: 'ok', 'failed' or None.

    'ok' only when the runner reports tests that ran and passed: a run of zero tests is 'failed' (Python 3.9
    prints "Ran 0 tests ... OK" and exits 0), an all-skipped run decides nothing, and so does a verdict line
    without its count ("OK" alone, `tail -n 1`). This is the runner's report, not a process exit: the pipe's
    status is tail's."""
    m = RUNNER.search(body.replace("2>&1", " "))
    lines = [l.strip() for l in text.rstrip().split("\n") if l.strip()]
    if not m or not lines or len(text) > MAX_TRUSTED_OUTPUT:
        return None
    if m.group("mod") == "unittest":
        ran = UNITTEST_RAN.match(lines[-2]) if len(lines) > 1 else None
        v = UNITTEST_VERDICT.match(lines[-1])
        if not ran or not v:
            return None
        n = int(ran.group("n"))
        if v.group("none") or n == 0:
            return "failed"
        if v.group("word") == "FAILED":
            return "failed"
        counts = dict((k.strip(), int(c)) for k, c in (x.split("=") for x in (v.group("counts") or "").split(", ") if x))
        return "ok" if n - counts.get("skipped", 0) > 0 else None
    v = PYTEST_SUMMARY.match(lines[-1])
    if not v:
        return None
    if v.group("summary") == "no tests ran":
        return "failed"
    counts = {}
    for part in v.group("summary").split(", "):
        c, word = part.split(" ")
        if word not in PYTEST_WORDS:
            return None
        counts[word] = counts.get(word, 0) + int(c)
    if counts.get("failed") or counts.get("error") or counts.get("errors"):
        return "failed"
    if counts.get("passed"):
        return "ok"
    ran = sum(counts.get(w, 0) for w in ("skipped", "xfailed", "xpassed", "rerun"))
    return "failed" if not ran and counts.get("deselected") else None  # none selected: nothing ran


def _ran_and_passed(step: str, *texts: str) -> bool:
    """For a unittest or pytest step that exited 0: its own report shows tests that ran and passed. Zero tests
    (Python 3.9-3.11 exit 0) and all-skipped runs exit 0 without proving anything. Other steps pass as they are.
    The verdict goes to stderr for unittest and stdout for pytest; Claude Code may also join the two."""
    if not RUNNER.search(step.replace("2>&1", " ")):
        return True
    texts = tuple(t for t in texts if t) + ("\n".join(t for t in texts if t),)
    return any(_runner_verdict(step, t[-MAX_TRUSTED_OUTPUT:]) == "ok" for t in texts)


def outcome(command: str, response: Any) -> Tuple[str, str, Optional[int]]:
    """How the task step of a command that exited 0 really went: ("ok" | "failed" | "unknown", step, code).
    `code` is the step's process exit only when known; it is None when the runner's own verdict line decided
    (`runner | tail`), because the shell's status is then tail's.

    Claude Code's `hiddenRunFailure` says the line failed, not which step: it gives "failed" with no code, and
    `failed_step()` then decides whether the evidence names a step. A `cmd; echo "exit=$?"` marker is trusted
    only when it must be the shell's own last line; otherwise the result is unknown, and unknown teaches
    nothing. A test runner's exit 0 is "ok" only when its report shows tests that ran and passed.
    """
    response = response if isinstance(response, dict) else {"stdout": str(response or "")}
    hidden = bool(response.get("hiddenRunFailure"))
    stdout = str(response.get("stdout") or "")
    stderr = str(response.get("stderr") or "")
    m = MASKED.match(command.strip())
    if not m:
        step = _tail_pipe(command)
        if step and not hidden and not response.get("interrupted"):
            verdict = _runner_verdict(step, stdout)
            if verdict:  # the runner's report on its own step; its exit status stays unknown (None)
                return verdict, step, None
        if hidden:
            return "failed", command, None
        return ("ok", command, 0) if _ran_and_passed(command, stdout, stderr) else ("unknown", command, None)
    body = m.group("body")
    if response.get("interrupted") or len(stdout) > MAX_TRUSTED_OUTPUT or SKIPS_ECHO.search(body):
        return "unknown", body, None
    step = _tail_pipe(body)
    if step:  # `runner | tail; echo $?`: the marker is tail's status, so only the runner's verdict line decides
        lines = stdout.rstrip("\n").split("\n")
        verdict = _runner_verdict(step, "\n".join(lines[:-1])) if len(lines) > 1 else None
        return (verdict, step, None) if verdict else ("unknown", body, None)
    last = stdout.rstrip("\n").rsplit("\n", 1)[-1].strip()
    hit = re.fullmatch(re.escape(m.group("label").strip()) + r"\s*(\d{1,3})", last)
    if not hit:
        return ("failed", body, None) if hidden else ("unknown", body, None)
    code = int(hit.group(1))
    if code == 0:
        if hidden:  # the marker says 0 and Claude Code says something failed: nothing is known
            return "unknown", body, None
        return ("ok", body, 0) if _ran_and_passed(body, stdout.rstrip("\n").rsplit("\n", 1)[0], stderr) else ("unknown", body, None)
    return "failed", body, code


def split_shell(command: str) -> tuple:
    """Split a command line into simple-command texts and the separators between them
    (`&&`, `||`, `;`, `|`, `&`, newline), ignoring separators inside quotes or after a backslash."""
    texts, seps, cur, quote, i = [], [], [], None, 0
    while i < len(command):
        ch = command[i]
        if quote:
            cur.append(ch)
            if ch == "\\" and quote == '"' and i + 1 < len(command):
                cur.append(command[i + 1])
                i += 1
            elif ch == quote:
                quote = None
        elif ch == "\\" and i + 1 < len(command):
            cur += [ch, command[i + 1]]
            i += 1
        elif ch in "'\"":
            quote = ch
            cur.append(ch)
        elif command.startswith(("&&", "||"), i):
            texts.append("".join(cur)); seps.append(command[i:i + 2]); cur = []
            i += 1
        elif ch in ";|\n" or (ch == "&" and not command.startswith(">", i + 1) and not (cur and cur[-1] in "<>")):
            texts.append("".join(cur)); seps.append(ch); cur = []
        else:
            cur.append(ch)
        i += 1
    texts.append("".join(cur))
    return texts, seps


def signature(command: str, root: Path) -> Optional[Dict[str, Any]]:
    """What task a command serves and where, or None for commands that are not task runs.

    "cmd" is the task step itself (a leading `cd` plus the segment carrying the task, without
    redirections, with the project root made relative); "verified" says whether the command's exit
    status is that step's own (it is last, or only `&&` follows it: not piped, not `;`-chained).
    """
    root = Path(root)
    texts, seps = split_shell(command)
    seps = seps + [""]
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
        # Only the program that runs names the task: argv[0], or the module after `-m`, or the tool after a
        # runner (`npx jest`); `pip install flake8` or `which pytest` do not run it.
        prog = [os.path.basename(argv[0])]
        if "-m" in argv[:-1]:
            prog.append(argv[argv.index("-m") + 1])
        if os.path.basename(argv[0]) in ("npx", "pnpx", "bunx", "uvx") and len(argv) > 1:
            prog.append(os.path.basename(argv[1]))
        found.update(TOOL_GOALS[name] for name in prog if name in TOOL_GOALS)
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
    verified = all(sep in ("&&", "") for sep in seps[last_goal:]) and "&" not in seps
    # A non-zero exit of the whole line can be the step's own only when nothing follows it and only `cd`s are
    # joined to it by `&&`; failed_step() also checks that those `cd`s lead somewhere, so the step ran.
    n = last_goal
    while n > 0 and seps[n - 1] == "&&" and _argv(texts[n - 1])[:1] == ["cd"]:
        n -= 1
    owns_exit = (not any(_argv(t) for t in texts[last_goal + 1:]) and "&" not in seps
                 and (n == 0 or seps[n - 1] != "&&"))
    return {"cmd": step[:200], "goal": sorted(goal), "area": sorted(area), "verified": verified, "owns_exit": owns_exit}


def _reported(command: str, text: str) -> Optional[Tuple[str, str]]:
    """(runner step, 'ok' | 'failed') when the output holds the report of the line's only unittest or pytest
    step, and that report can only be the runner's own; else None. Last, its report is the output's last
    lines (or tail's); followed by other steps, it must be the output's one and only report."""
    if not text or len(text) > MAX_TRUSTED_OUTPUT:
        return None
    piped = _tail_pipe(command)
    if piped:
        verdict = _runner_verdict(piped, text)
        return (piped, verdict) if verdict else None
    texts, seps = split_shell(command)
    seps = seps + [""]
    runners = [n for n, t in enumerate(texts) if RUNNER.search(t.replace("2>&1", " ").strip())]
    if len(runners) != 1 or "&" in seps or seps[runners[0]] == "|":
        return None
    n = runners[0]
    step = texts[n].strip()
    if n > 0 and seps[n - 1] == "&&" and _argv(texts[n - 1])[:1] == ["cd"]:
        step = texts[n - 1].strip() + " && " + step
    if not any(_argv(t) for t in texts[n + 1:]):
        verdict = _runner_verdict(step, text)
        return (step, verdict) if verdict else None
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    if RUNNER.search(step.replace("2>&1", " ")).group("mod") == "unittest":
        found = [i for i, l in enumerate(lines) if UNITTEST_RAN.match(l)]
        block = lines[found[0]:found[0] + 2] if len(found) == 1 else []
    else:
        found = [i for i, l in enumerate(lines) if PYTEST_SUMMARY.match(l)]
        block = lines[found[0]:found[0] + 1] if len(found) == 1 else []
    verdict = _runner_verdict(step, "\n".join(block)) if block else None
    return (step, verdict) if verdict else None


def _cds_resolve(command: str, cwd: Path) -> bool:
    """Every `cd` joined by `&&` to the line's last step names a directory that exists, followed from `cwd`.
    Otherwise a failed `cd` may have ended the line before the step started. A target that cannot be
    resolved without the shell (`$VAR`, `cd -`, options) counts as not resolved."""
    texts, seps = split_shell(command)
    n = max(i for i, t in enumerate(texts) if _argv(t))
    here = Path(cwd)
    cds = []
    while n > 0 and seps[n - 1] == "&&" and _argv(texts[n - 1])[:1] == ["cd"]:
        n -= 1
        cds.insert(0, _argv(texts[n]))
    for argv in cds:
        if len(argv) != 2 or "$" in argv[1] or argv[1].startswith("-"):
            return False
        here = here / os.path.expanduser(argv[1])
        if not here.is_dir():
            return False
    return True


def failed_step(command: str, code: Optional[int], text: str, root: Path,
                cwd: Optional[str] = None) -> Optional[Tuple[str, Optional[int]]]:
    """For a command line that failed as a whole: (the task step the failure is evidence against, its exit code
    or None), or None when the evidence does not identify that step. `code` is the line's exit status, or None
    when Claude Code only flagged a hidden failure; neither names a step by itself. The status counts when it
    is the step's own (`owns_exit`) and its `cd`s lead to existing directories (from `cwd`, else the root);
    otherwise only the runner's own report can name a failed test step."""
    sig = signature(command, root)
    if sig is None:
        return None
    if code is not None and sig["owns_exit"] and _cds_resolve(command, Path(cwd or root)):
        return command, code
    found = _reported(command, text)
    return (found[0], None) if found and found[1] == "failed" else None


def exit_code(error: str) -> Optional[int]:
    m = EXIT.match(error or "")
    return int(m.group(1)) if m else None


def same_task(failure: Dict[str, Any], success: Dict[str, Any]) -> bool:
    if not set(failure["goal"]) & set(success["goal"]):
        return False
    fa, sa = set(failure["area"]), set(success["area"])
    return not fa or not sa or bool(fa & sa)
