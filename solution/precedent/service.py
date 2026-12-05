"""Application service: the use cases behind the CLI and the hooks.

Each mutating use case runs under the store lock: load -> domain decision -> save -> reconcile
projections, so the canonical store and the generated instruction files never drift apart
(and if a run is interrupted between the two, the next reconcile repairs it).
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import subprocess
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from . import items as domain
from . import projector
from .scope import area_mentioned, area_words, command_matches, matches_any, task_matches
from .secrets import SecretGuard
from .store import (Paths, SecretRejected, StoreCorrupt, load_knowledge, locked, persist, read_json, remove, repair,
                    save_knowledge, write_json)

SESSION_TTL_DAYS = 7


def utc_now() -> _dt.datetime:
    return _dt.datetime.now(_dt.timezone.utc)


def git_head(root: Path) -> Optional[str]:
    try:
        out = subprocess.run(["git", "rev-parse", "--short=12", "HEAD"], cwd=root, capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() if out.returncode == 0 and out.stdout.strip() else None


def find_root(start: Optional[str] = None) -> Path:
    env = os.environ.get("PRECEDENT_PROJECT_DIR") or os.environ.get("CLAUDE_PROJECT_DIR")
    if env and Path(env).is_dir():
        return Path(env)
    cwd = Path(start or os.getcwd())
    try:
        out = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=cwd, capture_output=True, text=True, timeout=3)
        if out.returncode == 0 and out.stdout.strip():
            return Path(out.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        pass
    return cwd


def strings_in(value: Any) -> List[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in strings_in(v)]
    if isinstance(value, list):
        return [s for v in value for s in strings_in(v)]
    return []


class Precedent:
    def __init__(self, root: Path, guard: Optional[SecretGuard] = None,
                 now: Callable[[], _dt.datetime] = utc_now, session_id: Optional[str] = None):
        self.root = Path(root)
        self.paths = Paths(self.root)
        self.guard = guard or SecretGuard(self.root)
        self.now = now
        self.session_id = session_id if session_id is not None else os.environ.get("PRECEDENT_SESSION_ID")

    # ---- recording -------------------------------------------------------------------------
    def record(self, raw_text: str) -> Dict[str, Any]:
        try:
            raw = json.loads(raw_text)
        except ValueError:
            return {"result": "rejected", "field": "record", "reason": "input is not valid JSON"}
        # Secret check on the raw input first, before validation can echo anything back.
        for text in strings_in(raw):
            findings = self.guard.findings(text)
            if findings:
                return {"result": "rejected", "field": self._field_with(raw, text), "reason": "possible secret (" + ", ".join(sorted(set(findings))) + ")",
                        "hint": "Nothing was stored. Restate it without the value: name the variable or file that holds it instead."}
        try:
            record = domain.validate_record(raw)
        except domain.Invalid as e:
            return {"result": "rejected", "field": e.field, "reason": e.message}
        now = self.now()
        try:
            with locked(self.paths, self.guard):
                data = load_knowledge(self.paths)
                result, new_items = domain.apply_record(record, data["items"], now.date().isoformat(),
                                                        now.isoformat(timespec="seconds"), git_head(self.root))
                if result["action"] == "added":
                    data["items"] = new_items
                    save_knowledge(self.paths, data, self.guard)
                    projector.reconcile(self.paths, data["items"], self.guard)
                if result["action"] in ("added", "duplicate") and record["cue"]:
                    self._set_cue_state(record["cue"], "resolved")
        except domain.Invalid as e:
            return {"result": "rejected", "field": e.field, "reason": e.message}
        except SecretRejected as e:
            return {"result": "rejected", "field": "record", "reason": str(e)}
        except StoreCorrupt as e:
            return {"result": "error", "reason": str(e) + ". Nothing was changed; run `precedent repair` to restore the last good copy."}
        return self._describe(result, data["items"], record)

    def _field_with(self, raw: Any, text: str, prefix: str = "") -> str:
        if isinstance(raw, dict):
            for k, v in raw.items():
                if text in strings_in(v):
                    return self._field_with(v, text, f"{prefix}.{k}" if prefix else k)
        if isinstance(raw, list):
            for i, v in enumerate(raw):
                if text in strings_in(v):
                    return self._field_with(v, text, f"{prefix}[{i}]")
        return prefix or "record"

    def _describe(self, result: Dict[str, Any], items: List[Dict[str, Any]], record: Dict[str, Any]) -> Dict[str, Any]:
        action = result["action"]
        if action == "duplicate":
            return {"result": "duplicate", "item": result["item"], "message": f"Already known as {result['item']}; nothing added."}
        if action == "needs_decision":
            return {"result": "needs_decision", "candidates": result["candidates"],
                    "message": "Similar knowledge exists. Re-run the same record with \"resolution\": "
                               "{\"supersedes\": [\"<id>\"]} if it replaces one, {\"narrows\": \"<id>\"} if it is an exception "
                               "to one, or {\"new\": true} if it is unrelated."}
        item = domain.find_item(items, result["item"])
        where = self.where(item)
        out = {"result": "recorded", "item": item["id"], "statement": item["statement"], "delivered_via": where,
               "message": f"Kept {item['id']} ({where})."}
        if result.get("superseded"):
            out["superseded"] = result["superseded"]
            out["message"] += " Replaced " + ", ".join(result["superseded"]) + "."
        return out

    def where(self, item: Dict[str, Any]) -> str:
        if projector.projectable(item):
            for name, content in projector.render([i for i in load_knowledge(self.paths)["items"]]).items():
                if item["id"] in content:
                    return ".claude/rules/precedent/" + name
        scope = item.get("scope") or {}
        if scope.get("paths") and scope.get("tasks"):
            return "path rule + injected when the task comes up"
        if scope.get("tasks"):
            return "injected when the task comes up"
        if scope.get("commands"):
            return "injected before matching commands"
        return ".precedent/knowledge.json"

    # ---- other use cases ---------------------------------------------------------------------
    def forget(self, item_id: str) -> Dict[str, Any]:
        today = self.now().date().isoformat()
        with locked(self.paths, self.guard):
            data = load_knowledge(self.paths)
            item = domain.find_item(data["items"], item_id)
            if item is None or item["status"] != "active":
                return {"result": "rejected", "reason": f"{item_id} is not an active item"}
            domain.retire(item, "forgotten at the user's request", today)
            save_knowledge(self.paths, data, self.guard)
            projector.reconcile(self.paths, data["items"], self.guard)
        return {"result": "retired", "item": item_id}

    def reconcile(self, force: bool = False) -> Dict[str, List[str]]:
        with locked(self.paths, self.guard):
            return projector.reconcile(self.paths, load_knowledge(self.paths)["items"], self.guard, force=force)

    def repair(self) -> str:
        with locked(self.paths, self.guard):
            msg = repair(self.paths, self.guard)
            projector.reconcile(self.paths, load_knowledge(self.paths)["items"], self.guard)
            return msg

    def status(self) -> str:
        try:
            items = load_knowledge(self.paths)["items"]
        except StoreCorrupt as e:
            return f"Precedent: {e}. Run `precedent repair`."
        act = domain.active(items)
        lines = [f"Precedent: {len(act)} active, {len(items) - len(act)} retired ({self.paths.knowledge.relative_to(self.root)})."]
        for i in act:
            lines.append(f"  {i['id']} [{i['kind']}] {i['statement']}  -> {self.where(i)}")
        cues = self._ledger().get("cues", [])
        if cues:
            counts: Dict[str, int] = {}
            for c in cues:
                counts[c["state"]] = counts.get(c["state"], 0) + 1
            lines.append("  cues this session: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
        return "\n".join(lines)

    # ---- cue ledger (local, per session, never holds prompt text) ----------------------------
    def _ledger_path(self, session_id: Optional[str] = None) -> Optional[Path]:
        sid = session_id or self.session_id
        if not sid:
            ledgers = sorted(self.paths.sessions.glob("*.json"), key=lambda p: p.stat().st_mtime) if self.paths.sessions.is_dir() else []
            return ledgers[-1] if ledgers else None
        safe = "".join(ch for ch in sid if ch.isalnum() or ch in "-_")[:80]
        return self.paths.sessions / f"{safe}.json"

    def _ledger(self, session_id: Optional[str] = None) -> Dict[str, Any]:
        path = self._ledger_path(session_id)
        return read_json(path, {}) if path else {}

    def _save_ledger(self, ledger: Dict[str, Any], session_id: Optional[str] = None) -> None:
        path = self._ledger_path(session_id)
        if path is not None:
            write_json(path, ledger, self.guard)

    def open_cue(self, label: str, prompt_id: Optional[str]) -> str:
        with locked(self.paths, self.guard):
            ledger = self._ledger()
            n = ledger.get("next", 1)
            cue = {"id": f"c{n}", "label": label, "prompt_id": (prompt_id or "")[:64], "created": int(time.time()),
                   "state": "open", "reminded": False}
            ledger.setdefault("cues", []).append(cue)
            ledger["next"] = n + 1
            self._save_ledger(ledger)
        return cue["id"]

    def _set_cue_state(self, cue_id: str, state: str) -> bool:
        ledger = self._ledger()
        for c in ledger.get("cues", []):
            if c["id"] == cue_id and c["state"] == "open":
                c["state"] = state
                self._save_ledger(ledger)
                return True
        return False

    def dismiss(self, cue_ids: List[str]) -> Dict[str, Any]:
        done = []
        with locked(self.paths, self.guard):
            for cid in cue_ids:
                if domain.CUE_ID.match(cid) and self._set_cue_state(cid, "dismissed"):
                    done.append(cid)
        return {"result": "dismissed", "cues": done}

    def cues_to_remind(self) -> List[Dict[str, Any]]:
        """Bounded reminders: each open cue is reminded once; an open cue already reminded lapses."""
        with locked(self.paths, self.guard):
            ledger = self._ledger()
            remind = []
            for c in ledger.get("cues", []):
                if c["state"] != "open":
                    continue
                if c["reminded"]:
                    c["state"] = "lapsed"
                else:
                    c["reminded"] = True
                    remind.append(c)
            if ledger:
                self._save_ledger(ledger)
        return remind

    # ---- delivery ledger and the first-write gate ----------------------------------------------
    def mark_loaded(self, file_path: str) -> None:
        path = Path(file_path)
        if path.parent != self.paths.rules:
            return
        with locked(self.paths, self.guard):
            ledger = self._ledger()
            loaded = ledger.setdefault("loaded", [])
            if path.name not in loaded:
                loaded.append(path.name)
                self._save_ledger(ledger)

    def first_write_gate(self, abs_path: str) -> List[Dict[str, Any]]:
        """Path-scoped items that apply to a new file whose rule file has not loaded yet.

        Each item revision is deferred at most once per session; this is context
        delivery, never a violation.
        """
        try:
            rel = Path(abs_path).resolve().relative_to(self.root.resolve()).as_posix()
        except ValueError:
            return []
        if Path(abs_path).exists():
            return []
        try:
            items = load_knowledge(self.paths)["items"]
        except StoreCorrupt:
            return []
        files = projector.files_by_item(items)
        with locked(self.paths, self.guard):
            ledger = self._ledger()
            loaded = set(ledger.get("loaded", []))
            deferred = ledger.setdefault("deferred", [])
            due = []
            for item in domain.active(items):
                paths = (item.get("scope") or {}).get("paths")
                name = files.get(item["id"])
                if not paths or name is None or name in loaded or not matches_any(paths, rel):
                    continue
                key = f"{item['id']}@{item['rev']}"  # once delivered by the gate, the item is in context
                if key in deferred or key in ledger.get("injected", []):
                    continue
                deferred.append(key)
                due.append(item)
            if due:
                self._save_ledger(ledger)
        return due

    def _deliver(self, wanted: Callable[[Dict[str, Any]], bool]) -> List[Dict[str, Any]]:
        """Active items selected by `wanted` that are not in context yet; marks them delivered.

        Delivery is tracked per item revision, so a revised item is delivered again.
        """
        try:
            items = load_knowledge(self.paths)["items"]
        except StoreCorrupt:
            return []
        files = projector.files_by_item(items)
        with locked(self.paths, self.guard):
            ledger = self._ledger()
            loaded = set(ledger.get("loaded", []))
            injected = ledger.setdefault("injected", [])
            due = []
            for item in domain.active(items):
                key = f"{item['id']}@{item['rev']}"
                if key in injected or key in ledger.get("deferred", []) or files.get(item["id"]) in loaded or not wanted(item):
                    continue
                injected.append(key)
                due.append(item)
            if due:
                self._save_ledger(ledger)
        return due

    def deliver_for_prompt(self, prompt: str) -> List[Dict[str, Any]]:
        def wanted(i: Dict[str, Any]) -> bool:
            scope = i.get("scope") or {}
            paths = scope.get("paths", [])
            if paths and area_words(paths) and area_mentioned(paths, prompt):
                return True  # the request names the item's area: deliver before a destination is chosen
            return (bool(scope.get("tasks")) and task_matches(scope["tasks"], prompt)
                    and area_mentioned(paths, prompt))
        return self._deliver(wanted)

    def deliver_for_command(self, command: str) -> List[Dict[str, Any]]:
        return self._deliver(lambda i: bool((i.get("scope") or {}).get("commands"))
                             and command_matches(i["scope"]["commands"], command))

    def reset_delivery(self) -> None:
        """After compaction the context no longer holds what was delivered, so deliver again."""
        with locked(self.paths, self.guard):
            ledger = self._ledger()
            if ledger:
                for key in ("loaded", "injected", "deferred"):
                    ledger.pop(key, None)
                self._save_ledger(ledger)

    def prune_sessions(self) -> None:
        if not self.paths.sessions.is_dir():
            return
        cutoff = time.time() - SESSION_TTL_DAYS * 86400
        for p in self.paths.sessions.glob("*.json"):
            if p.stat().st_mtime < cutoff:
                remove(p)

    # ---- defence in depth --------------------------------------------------------------------
    def sweep(self) -> int:
        """Defence in depth: purge every plugin-controlled copy that now matches a secret.

        Runs at session start, so a value that only became known later (a new .env entry) is
        removed from the store, its backup, session ledgers, the undo log and generated rule
        files. Returns the number of items purged from the store.
        """
        purged = 0
        with locked(self.paths, self.guard):
            unsafe = lambda p: p.exists() and not self.guard.is_safe(p.read_text(encoding="utf-8", errors="replace"))
            regenerate = False
            if self.paths.knowledge.exists():
                try:
                    data = load_knowledge(self.paths)
                except StoreCorrupt:
                    data = None
                if data is not None:
                    keep = [i for i in data["items"] if self.guard.is_safe(json.dumps(i, ensure_ascii=False))]
                    purged = len(data["items"]) - len(keep)
                    if purged:
                        data["items"] = keep
                        save_knowledge(self.paths, data, self.guard)
                        regenerate = True
            if unsafe(self.paths.backup):
                remove(self.paths.backup)
            for p in list(self.paths.sessions.glob("*.json")) if self.paths.sessions.is_dir() else []:
                if unsafe(p):
                    remove(p)
            if unsafe(self.paths.undo):
                lines = self.paths.undo.read_text(encoding="utf-8").splitlines()
                kept = [l for l in lines if self.guard.is_safe(l)]
                if kept:
                    persist(self.paths.undo, "\n".join(kept) + "\n", self.guard)
                else:
                    remove(self.paths.undo)
            for p in list(self.paths.rules.glob("*.md")) if self.paths.rules.is_dir() else []:
                if projector.inspect(p) != "foreign" and unsafe(p):
                    remove(p)
                    regenerate = True
            if regenerate:
                try:
                    projector.reconcile(self.paths, load_knowledge(self.paths)["items"], self.guard, force=True)
                except StoreCorrupt:
                    pass
        return purged
