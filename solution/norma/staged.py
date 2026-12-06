"""`norma check --staged`: check a proposed commit against the project's rules, from any terminal.

The policy is the `.norma/knowledge.json` in the index (staged or committed): an unstaged edit to it
changes nothing. The proposed changes are the index compared with HEAD (with the empty tree on an
initial commit), renames included. Only rules the user enabled with `norma enable-check <id>` are
checked, and only user-stated restrictions on paths qualify; reminders, observed lessons and command
restrictions stay with Claude-side enforcement.

Read-only by construction: this module imports nothing that writes, never builds a `Norma`, and runs
only git commands that read (with GIT_OPTIONAL_LOCKS=0, so not even an index refresh is written).
Expiry is evaluated in memory on a copy of the policy, with path conditions read from the index, so a
merged branch releases a restriction even when Claude is closed and the store has not been updated.

Exit status: 0 nothing breaks a checked rule (or nothing is configured), 1 a violation, 2 the check
could not run (no git, not a repository, an unreadable or invalid policy).
"""
from __future__ import annotations

import copy
import datetime as _dt
import os
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import enforce, lifecycle
from .items import in_force
from .store import StoreCorrupt, _parse

POLICY = ".norma/knowledge.json"
CONDITION_TYPES = {"until_date", "branch_merged", "path_exists", "path_absent", "stated"}


class CheckError(Exception):
    """The check could not run: exit status 2."""


def ineligible(item: Dict[str, Any]) -> Optional[str]:
    """Why an item cannot be checked on commits, or None. One policy type: a restriction on changing
    files or directories that the user stated (or a person they named)."""
    if item.get("status") != "active":
        return f"{item.get('id')} is not an active rule"
    if item.get("narrows"):
        return f"{item['id']} is an exception; enable the rule it narrows ({item['narrows']}) and the exception applies with it"
    if (item.get("source") or {}).get("speaker") == "observed":
        return f"{item['id']} is a lesson Norma observed; only a rule the user stated can be checked on commits"
    if not ((item.get("guard") or {}).get("paths")):
        return (f"{item['id']} restricts no files: only a rule with \"guard\": {{\"paths\": [...]}} can be checked on "
                "commits (reminders and command restrictions are not). If it does forbid changing files, record it again "
                f"with that guard and \"resolution\": {{\"supersedes\": [\"{item['id']}\"]}}, which keeps its exceptions "
                f"(do not undo it), then run `norma enable-check` on the new id")
    return None


# ---- git, read-only -----------------------------------------------------------------------------
def _git(cwd: Path, *args: str, stdin: str = "") -> subprocess.CompletedProcess:
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
    try:
        return subprocess.run(["git", *args], cwd=str(cwd), input=stdin.encode(), capture_output=True, env=env, timeout=20)
    except FileNotFoundError:
        raise CheckError("git is not installed or not on PATH") from None
    except (OSError, subprocess.SubprocessError) as e:
        raise CheckError(f"git could not run ({e})") from None


def _out(proc: subprocess.CompletedProcess) -> str:
    return proc.stdout.decode("utf-8", "replace")


def toplevel(cwd: Path) -> Path:
    proc = _git(cwd, "rev-parse", "--show-toplevel")
    if proc.returncode != 0 or not _out(proc).strip():
        raise CheckError("not inside a git work tree (run it from the repository you are committing to)")
    return Path(_out(proc).strip())


def head(root: Path) -> Optional[str]:
    proc = _git(root, "rev-parse", "--verify", "--quiet", "HEAD^{commit}")
    return _out(proc).strip() if proc.returncode == 0 and _out(proc).strip() else None


def empty_tree(root: Path) -> str:
    proc = _git(root, "hash-object", "-t", "tree", "--stdin")  # without -w: computed, never written
    if proc.returncode != 0:
        raise CheckError("git could not compute the empty tree")
    return _out(proc).strip()


def staged_policy(root: Path) -> Optional[str]:
    """The policy text from the index, or None when it is not staged or committed."""
    proc = _git(root, "ls-files", "--stage", "-z", "--", POLICY)
    entries = [e for e in _out(proc).split("\0") if e]
    if proc.returncode != 0:
        raise CheckError("git could not read the index")
    if not entries:
        return None
    stages = {e.split("\t", 1)[0].split()[2]: e.split("\t", 1)[0].split()[1] for e in entries}
    if "0" not in stages:
        raise CheckError(f"the staged {POLICY} has unresolved merge conflicts")
    blob = _git(root, "cat-file", "blob", stages["0"])
    if blob.returncode != 0:
        raise CheckError(f"the staged {POLICY} could not be read")
    try:
        return blob.stdout.decode("utf-8")
    except UnicodeDecodeError:
        raise CheckError(f"the staged {POLICY} is not UTF-8 text") from None


def staged_changes(root: Path, base: str) -> List[Tuple[str, str, Optional[str]]]:
    """(status letter, path, renamed-to path) for each staged change against base."""
    proc = _git(root, "diff", "--cached", "--name-status", "-z", "-M", "--no-ext-diff", "--no-color", base, "--")
    if proc.returncode != 0:
        raise CheckError("git could not list the staged changes")
    parts = _out(proc).split("\0")
    out, i = [], 0
    while i < len(parts) and parts[i]:
        status = parts[i][0]
        if status in "RC" and i + 2 < len(parts):
            out.append((status, parts[i + 1], parts[i + 2]))
            i += 3
        else:
            out.append((status, parts[i + 1] if i + 1 < len(parts) else "", None))
            i += 2
    return out


class IndexRepo(lifecycle.Repo):
    """lifecycle.Repo for the proposed commit: git reads only, and path conditions see the index."""

    def __init__(self, root: Path):
        super().__init__(root)
        self._index: Optional[List[str]] = None

    def git(self, *args: str) -> Optional[str]:
        try:
            proc = _git(self.root, *args)
        except CheckError:
            return None
        return _out(proc) if proc.returncode == 0 else None

    def files(self) -> List[str]:
        if self._index is None:
            self._index = sorted({f for f in (self.git("ls-files", "-z") or "").split("\0") if f})
        return self._index

    def exists(self, rel: str) -> bool:
        rel = rel.rstrip("/")
        return any(f == rel or f.startswith(rel + "/") for f in self.files())


# ---- policy -------------------------------------------------------------------------------------
def _well_formed(item: Dict[str, Any]) -> Optional[str]:
    """What is wrong with a checked rule (or one of its exceptions) as stored, or None."""
    guard = item.get("guard")
    if not item.get("narrows"):
        if not isinstance(guard, dict) or not isinstance(guard.get("paths"), list) \
                or not all(isinstance(p, str) and p for p in guard["paths"]):
            return "its guard.paths is not a list of paths"
    scope = item.get("scope") or {}
    if not isinstance(scope, dict) or not isinstance(scope.get("paths", []), list) \
            or not all(isinstance(p, str) for p in scope.get("paths", [])):
        return "its scope.paths is not a list of paths"
    conds = item.get("conditions") or []
    if not isinstance(conds, list):
        return "its conditions are not a list"
    for c in conds:
        if not isinstance(c, dict) or c.get("type") not in CONDITION_TYPES:
            return "it has a condition of an unknown kind"
        need = {"until_date": "date", "branch_merged": "branch", "path_exists": "path", "path_absent": "path"}.get(c["type"])
        if need and not isinstance(c.get(need), str):
            return f"its {c['type']} condition has no {need}"
        if c["type"] == "until_date":
            try:
                _dt.date.fromisoformat(c["date"])
            except ValueError:
                return f"its end date {c['date']!r} is not a date"
    if not isinstance(item.get("statement"), str):
        return "it has no statement"
    return None


def _until(item: Dict[str, Any]) -> str:
    from .projector import until
    return " or ".join(until(c) for c in item.get("conditions") or [])


def _describe(status: str, path: str, other: Optional[str], side: str) -> str:
    if status == "R":
        return f"{path} (renamed to {other})" if side == "old" else f"{path} (renamed from {other})"
    word = {"A": "added", "D": "deleted", "M": "modified", "T": "type changed", "U": "unmerged", "C": "copied"}.get(status, "changed")
    return f"{path} ({word})"


def evaluate(cwd: Path, today: Optional[str] = None) -> Tuple[int, List[str]]:
    """Run the check from cwd. Returns (exit status, report lines). Writes nothing."""
    today = today or _dt.datetime.now(_dt.timezone.utc).date().isoformat()
    try:
        return _evaluate(Path(cwd), today)
    except CheckError as e:
        return 2, [f"norma: cannot check the staged commit: {e}."]


def _evaluate(cwd: Path, today: str) -> Tuple[int, List[str]]:
    root = toplevel(cwd)
    base = head(root)
    text = staged_policy(root)
    notes: List[str] = []
    if text is None:
        if base and _git(root, "cat-file", "-e", f"{base}:{POLICY}").returncode == 0:
            return 0, [f"norma: this commit removes {POLICY}, so it carries no rules to check; nothing checked."]
        if (root / POLICY).is_file():
            return 0, [f"norma: {POLICY} is not staged or committed, so it is not part of this commit's policy; "
                       f"nothing checked. Stage it first: git add {POLICY}"]
        return 0, ["norma: no Norma policy in this repository (no staged or committed .norma/knowledge.json); nothing checked."]
    try:
        items = _parse(text, Path(POLICY + " (staged)"))["items"]
    except StoreCorrupt as e:
        raise CheckError(str(e)) from None
    worktree = root / POLICY
    try:
        if worktree.read_text(encoding="utf-8") != text:
            notes.append(f"note: {POLICY} has unstaged changes; the staged version was used.")
    except (OSError, UnicodeDecodeError):
        notes.append(f"note: {POLICY} is missing or unreadable in the working tree; the staged version was used.")
    changes = staged_changes(root, base or empty_tree(root))
    if any(POLICY in (p, o) for _, p, o in changes):  # a deliberate rule change travels with its files: say so
        notes.append(f"note: this commit changes {POLICY}; the staged version is the one checked.")
    marked = [i for i in items if i.get("staged_check")]
    for item in marked:
        problem = _well_formed(item)
        if problem:
            raise CheckError(f"the staged {POLICY} is invalid: rule {item['id']}: {problem}")
    rules = []
    for item in marked:
        why = ineligible(item)
        if why and item.get("status") == "active":
            notes.append(f"note: ignored: {why}.")
        elif not why:
            rules.append(item)
    if not rules:
        return 0, notes + ["norma: no rule is enabled as a staged check (`norma enable-check <id>`); nothing checked."]
    ids = {r["id"] for r in rules}
    exceptions = [i for i in items if i.get("narrows") in ids and i.get("status") == "active"]
    for e in exceptions:
        problem = _well_formed(e)
        if problem:
            raise CheckError(f"the staged {POLICY} is invalid: exception {e['id']}: {problem}")

    exception_ids = {e["id"] for e in exceptions}
    # Expiry, in memory: a copy, so the lifecycle bookkeeping it updates is never kept.
    work = copy.deepcopy(items)
    repo = IndexRepo(root)
    for item in work:
        if item["id"] in ids or item["id"] in exception_ids:
            event = lifecycle.check_conditions(repo, item, today)
            if event and event["event"] == "ended":
                item["status"] = "retired"
                if item["id"] in ids:
                    notes.append(f"norma: {item['id']} no longer applies: {event['reason']}.")
            elif event and event["event"] == "review" and item["id"] in ids:
                notes.append(f"note: {item['id']}: {event['reason']}; it is checked as still in force.")
    live = [i for i in work if i["id"] in ids and in_force(i, work)]
    paths = sorted({p for _, p, o in changes for p in (p, o) if p})
    act = {"kind": "commit", "commands": [], "writes": paths}
    report: List[str] = []
    broken = 0
    for rule in live:
        bad = {h[1] for h in enforce.uncovered(rule, work, act, root) if h[0] == "path"}
        if not bad:
            continue
        broken += 1
        report.append(f"  rule {rule['id']}: {rule['statement']}")
        if rule.get("rationale"):
            report.append(f"    why: {rule['rationale']}")
        if rule.get("conditions"):
            report.append(f"    applies until: {_until(rule)}")
        src = rule.get("source") or {}
        report.append(f"    set by: {str(src.get('speaker', 'user')).replace('named:', '')}, {src.get('date', '?')}")
        for e in (x for x in work if x.get("narrows") == rule["id"] and in_force(x, work)):
            report.append(f"    exception: {', '.join((e.get('scope') or {}).get('paths') or []) or e['statement']} ({e['id']})")
        report.append("    staged:")
        for status, p, other in changes:
            if p in bad:
                report.append("      " + _describe(status, p, other, "old"))
            if other and other in bad:
                report.append("      " + _describe(status, other, p, "new"))
    if broken:
        head_line = f"norma: this commit breaks {broken} project rule{'s' if broken > 1 else ''} (checked {len(paths)} staged path{'s' if len(paths) != 1 else ''}):"
        return 1, notes + [head_line] + report + [
            "To commit, unstage those paths (git restore --staged <path>) or wait until the rule ends. "
            f"Rules come from the staged {POLICY}."]
    held = ", ".join(r["id"] for r in live)
    count = f"{len(paths)} staged path{'s' if len(paths) != 1 else ''}"
    if not paths:
        tail = "norma: nothing is staged; nothing to check."
    elif live:
        tail = f"norma: {count} checked against {held}: nothing breaks it."
    else:
        tail = f"norma: {count}; no enabled rule is in force, so nothing to check."
    return 0, notes + [tail]
