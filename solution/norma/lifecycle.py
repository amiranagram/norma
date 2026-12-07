"""Lifecycle: when a rule stops applying, and when what it names has moved.

Conditions end an item when they become true (a date passing, a branch merging, a path
appearing or disappearing). Watched targets are the files an item named when it was recorded;
a target that moved is followed only when the evidence names exactly one replacement,
otherwise the item goes to needs-review. A target that did not exist at record time is never
watched, so a rule that forbids creating a file stays in force while the file is absent.

Everything here is local: git (optional) and the file system. No network.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import os
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

from .scope import matches_any
from .secrets import SKIP_DIRS

PATH_TOKEN = re.compile(r"(?<![\w@:/.-])((?:[\w.@-]+/)+[\w.@-]*[\w@-]|[\w-]+\.(?:sh|js|ts|py|json|mjs|cjs|tsx|jsx|toml|ya?ml|rb|go))(?![\w/-])")
MAX_WALK_FILES = 20000
# Branch names and commit ids come from the committed store, which is untrusted repo data:
# never let one reach git as an option.
SAFE_REF = re.compile(r"^(?!-)(?!.*\.\.)[A-Za-z0-9._/@+-]{1,100}$")


class Repo:
    """Local facts about the project, read through git when it is available."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self._git_ok: Optional[bool] = None

    def git(self, *args: str) -> Optional[str]:
        try:
            out = subprocess.run(["git", *args], cwd=self.root, capture_output=True, text=True, timeout=5)
        except (OSError, subprocess.SubprocessError):
            return None
        return out.stdout if out.returncode == 0 else None

    def has_git(self) -> bool:
        if self._git_ok is None:
            self._git_ok = self.git("rev-parse", "--git-dir") is not None
        return self._git_ok

    def branch_ref(self, name: str) -> Optional[str]:
        """The one ref a branch name means here: the local branch, else origin's copy of it."""
        if not SAFE_REF.match(name or ""):
            return None
        for ref in (f"refs/heads/{name}", f"refs/remotes/origin/{name}"):
            if self.git("rev-parse", "--verify", "--quiet", ref + "^{commit}"):
                return ref
        return None

    def branch_tip(self, name: str) -> Optional[str]:
        ref = self.branch_ref(name)
        out = self.git("rev-parse", "--verify", "--quiet", "--short=12", ref + "^{commit}") if ref else None
        return out.strip() if out and out.strip() else None

    def default_branch(self) -> Optional[str]:
        """A branch name (never "origin/..."): origin's HEAD, else a conventional name, local before origin."""
        out = (self.git("symbolic-ref", "--quiet", "refs/remotes/origin/HEAD") or "").strip()
        prefix = "refs/remotes/origin/"
        if out.startswith(prefix) and self.branch_ref(out[len(prefix):]):
            return out[len(prefix):]
        names = ("main", "master", "trunk", "develop")
        for ref in ("refs/heads/", prefix):
            for name in names:
                if self.git("rev-parse", "--verify", "--quiet", ref + name + "^{commit}"):
                    return name
        return None

    def is_ancestor(self, commit: str, other: str) -> Optional[bool]:
        """Whether commit is in other's history; both are commit ids or full refs."""
        if not SAFE_REF.match(commit or "") or not SAFE_REF.match(other or ""):
            return None
        try:
            out = subprocess.run(["git", "merge-base", "--is-ancestor", commit, other], cwd=self.root,
                                 capture_output=True, timeout=5)
        except (OSError, subprocess.SubprocessError):
            return None
        return {0: True, 1: False}.get(out.returncode)

    def merged_into(self, commit: str, branch: str) -> Optional[bool]:
        """Whether commit is in the branch, resolved as branch_ref resolves it; None if the branch is not here."""
        ref = self.branch_ref(branch)
        return self.is_ancestor(commit, ref) if ref else None

    def exists(self, rel: str) -> bool:
        return (self.root / rel).exists()

    def glob_exists(self, pattern: str) -> bool:
        if not any(ch in pattern for ch in "*?[{"):
            return self.exists(pattern.rstrip("/"))
        return any(matches_any([pattern], f) for f in self.files())

    def files(self) -> List[str]:
        if self.has_git():
            out = self.git("ls-files", "-co", "--exclude-standard", "-z")
            if out is not None:
                return [f for f in out.split("\0") if f and (self.root / f).is_file()]
        found = []
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
            for name in filenames:
                found.append(Path(dirpath, name).relative_to(self.root).as_posix())
                if len(found) >= MAX_WALK_FILES:
                    return found
        return found

    def blob(self, rel: str) -> Optional[str]:
        """A short git blob id of a file's content (computed here, so it works without git).

        Kept to 16 hex digits: long hex strings look like secrets to the guard, and 64 bits
        are plenty to tell a project's files apart."""
        try:
            data = (self.root / rel).read_bytes()
        except OSError:
            return None
        return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()[:16]

    def renamed_from(self, old: str, since: Optional[str]) -> List[str]:
        """Where git says `old` went since commit `since` (committed, staged or in the work tree)."""
        if not since or not re.match(r"^[0-9a-f]{7,40}$", since) or not self.has_git():
            return []
        out = self.git("diff", "-M", "--name-status", "-z", since) or ""
        parts = out.split("\0")
        found, i = [], 0
        while i < len(parts):
            status = parts[i]
            if status.startswith("R") and i + 2 < len(parts):
                if parts[i + 1] == old:
                    found.append(parts[i + 2])
                i += 3
            else:
                i += 2
        return found

    def same_content(self, blob: str, size: int) -> List[str]:
        out = []
        for f in self.files():
            try:
                if (self.root / f).stat().st_size != size:
                    continue
            except OSError:
                continue
            if self.blob(f) == blob:
                out.append(f)
        return out


# ---- record time
def watch_list(repo: Repo, item: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Files the item names that exist now: those are followed if they move."""
    names = list(item.get("targets") or [])
    for text in (item.get("statement") or "", item.get("rationale") or ""):
        names += [m.group(1) for m in PATH_TOKEN.finditer(text.replace("`", " "))]
    out, seen = [], set()
    for name in names:
        rel = name.strip().lstrip("./").rstrip("/")
        if not rel or rel in seen or any(ch in rel for ch in "*?[{") or ".." in rel.split("/"):
            continue
        seen.add(rel)
        path = repo.root / rel
        if path.is_file():
            out.append({"path": rel, "blob": repo.blob(rel), "size": path.stat().st_size})
    return out


BRANCH_WORD = re.compile(r"[`'\"]?([A-Za-z0-9._/-]+)[`'\"]?\s+branch\b|\bbranch\s+[`'\"]?([A-Za-z0-9._/-]+)", re.I)
NOT_A_BRANCH = {"the", "a", "an", "this", "that", "our", "your", "their", "its", "his", "her", "feature", "is", "gets",
                "has", "was", "be", "been", "merged", "merges", "lands"}


def merged_branch_named(repo: Repo, text: str) -> Optional[str]:
    """An existing branch that text says something waits for to merge ("until the migration branch merges")."""
    if not re.search(r"\bmerg", text or "", re.I) or not repo.has_git():
        return None
    for m in BRANCH_WORD.finditer(text):
        name = m.group(1) or m.group(2)
        if name and name.lower() not in NOT_A_BRANCH and repo.branch_tip(name):
            return name
    return None


def prepare_conditions(repo: Repo, conditions: List[Dict[str, Any]], today: str) -> List[Dict[str, Any]]:
    """Check conditions against the project when they are recorded. Raises ValueError with a reason."""
    out = []
    for c in conditions:
        c = dict(c)
        if c["type"] == "stated":
            name = merged_branch_named(repo, c.get("description") or "")
            if name:
                raise ValueError(f"a branch named {name} exists, so Norma can tell when it is merged: use "
                                 f"{{\"type\": \"branch_merged\", \"branch\": \"{name}\"}} instead of a stated condition")
        if c["type"] == "until_date":
            try:
                _dt.date.fromisoformat(c["date"])
            except ValueError:
                raise ValueError(f"{c['date']} is not a real date")
            if c["date"] < today:
                raise ValueError(f"the end date {c['date']} has already passed")
        elif c["type"] == "branch_merged":
            if not repo.has_git():
                raise ValueError("branch_merged needs git, and this project has none; use a date or a stated condition")
            tip = repo.branch_tip(c["branch"])
            if tip is None:
                raise ValueError(f"no branch named {c['branch']} was found (local or origin); check the name")
            into = c.get("into") or repo.default_branch()
            if not into or repo.branch_tip(into) is None:
                raise ValueError("could not tell which branch it merges into; add \"into\": \"<branch>\"")
            c["into"] = into
            c["tip"] = tip
            c["seen_unmerged"] = repo.merged_into(tip, into) is False
        out.append(c)
    return out


# ---- evaluation
def _event(item: Dict[str, Any], event: str, reason: str, **extra: Any) -> Dict[str, Any]:
    return dict({"item": item["id"], "event": event, "reason": reason, "statement": item["statement"]}, **extra)


def check_conditions(repo: Repo, item: Dict[str, Any], today: str) -> Optional[Dict[str, Any]]:
    """The first lifecycle event the item's conditions produce now (mutates condition bookkeeping)."""
    for c in item.get("conditions") or []:
        t = c["type"]
        if t == "until_date" and today > c["date"]:
            return _event(item, "ended", f"its last day, {c['date']}, has passed")
        if t == "path_exists" and repo.glob_exists(c["path"]):
            return _event(item, "ended", f"{c['path']} now exists")
        if t == "path_absent" and not repo.glob_exists(c["path"]):
            return _event(item, "ended", f"{c['path']} no longer exists")
        if t == "branch_merged":
            ev = _check_branch(repo, item, c)
            if ev:
                return ev
    return None


def _check_branch(repo: Repo, item: Dict[str, Any], c: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    branch, into = c["branch"], c.get("into")
    if not repo.has_git() or not into:
        if not c.get("unverifiable"):
            c["unverifiable"] = True
            return _event(item, "review", f"cannot check whether {branch} was merged (no git or no target branch)")
        return None
    tip = repo.branch_tip(branch)
    if tip:
        last = c.get("tip")
        # New work on the branch since it was last seen (it grew from that tip) counts as unmerged work, even
        # when no session saw it before it merged: a branch recorded at the same commit as its target.
        grew = bool(last) and tip != last and repo.is_ancestor(last, tip) is True
        c["tip"] = tip
        merged = repo.merged_into(tip, into)
        if merged is False:
            c["seen_unmerged"] = True
        elif merged and (c.get("seen_unmerged") or grew):
            return _event(item, "ended", f"branch {branch} was merged into {into}")
        return None
    # The branch is gone. Only a tip some session saw ahead of `into` tells what its work was; the commit it
    # shared with `into` at record time, or a merge message, proves nothing about work added after it.
    last = c.get("tip")
    landed = repo.merged_into(last, into) if last and c.get("seen_unmerged") else None
    if landed:
        return _event(item, "ended", f"branch {branch} was merged into {into} (and then deleted)")
    if not c.get("deleted_unmerged"):
        c["deleted_unmerged"] = True
        if landed is False:
            return _event(item, "note", f"branch {branch} was deleted without being merged into {into}, so the rule still applies")
        return _event(item, "note", f"branch {branch} was deleted. Norma can’t verify whether {branch} was merged into "
                                    f"{into}, so the rule still applies")
    return None


def check_targets(repo: Repo, item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    since = (item.get("evidence") or {}).get("commit")
    for w in item.get("watch") or []:
        if repo.exists(w["path"]):
            continue
        found = set(repo.renamed_from(w["path"], since)) | set(repo.same_content(w["blob"], w["size"]))
        found = sorted(f for f in found if f != w["path"] and repo.exists(f))
        if len(found) == 1:
            return _event(item, "updated", f"{w['path']} was moved to {found[0]}", old=w["path"], new=found[0])
        if found:
            return _event(item, "review", f"{w['path']} is gone and could have moved to any of: {', '.join(found)}")
        return _event(item, "review", f"{w['path']} no longer exists and no replacement was found")
    return None


def rewrite_reference(item: Dict[str, Any], old: str, new: str, repo: Repo, today: str) -> None:
    """Point the item at the moved file: statement, rationale, targets, and the paths and commands of its scope
    and guard, so a protected script stays protected under its new name and the old name stops matching."""
    def sub(text: Optional[str]) -> Optional[str]:
        # `./scripts/x.sh` names the same file as `scripts/x.sh`; the prefix is kept as written.
        return re.sub(r"(?<![\w/.-])(\./)?" + re.escape(old) + r"(?![\w-])", lambda m: (m.group(1) or "") + new,
                      text) if text else text

    item["statement"] = sub(item["statement"])
    item["rationale"] = sub(item.get("rationale"))
    item["targets"] = [sub(t) for t in item.get("targets") or []]
    for part in (item.get("scope") or {}, item.get("guard") or {}):
        for key in ("paths", "commands"):
            if part.get(key):
                part[key] = [sub(p) for p in part[key]]
    if (item.get("guard") or {}).get("alternative"):
        item["guard"]["alternative"] = sub(item["guard"]["alternative"])
    for w in item.get("watch") or []:
        if w["path"] == old:
            w.update(path=new, blob=repo.blob(new), size=(repo.root / new).stat().st_size)
    item["rev"] += 1
    item["revisions"].append({"rev": item["rev"], "date": today, "change": f"reference {old} -> {new} (moved)"})
