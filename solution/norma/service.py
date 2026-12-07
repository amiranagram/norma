"""Application service: the use cases behind the CLI and the hooks.

Each mutating use case runs under the store lock: load -> domain decision -> save -> reconcile
projections, so the canonical store and the generated instruction files never drift apart
(and if a run is interrupted between the two, the next reconcile repairs it).
"""
from __future__ import annotations

import contextlib
import datetime as _dt
import hashlib
import json
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import advisory, cues, enforce, failures, instructions, intent, lifecycle, projector
from . import items as domain
from .projector import until
from .scope import area_mentioned, area_words, command_matches, matches_any, task_matches, topic_words
from .secrets import SecretGuard
from .staged import ineligible
from .store import (Paths, SecretRejected, StoreCorrupt, load_knowledge, locked, persist, read_json, remove, repair,
                    save_knowledge, write_json)

SESSION_TTL_DAYS = 7
MANAGED_ID = re.compile(r"; (k-[0-9a-f]{6,12})\)_\s*$", re.M)


def utc_now() -> _dt.datetime:
    return _dt.datetime.now(_dt.timezone.utc)


def git_head(root: Path) -> Optional[str]:
    try:
        out = subprocess.run(["git", "rev-parse", "--short=12", "HEAD"], cwd=root, capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() if out.returncode == 0 and out.stdout.strip() else None


def find_root(start: Optional[str] = None) -> Path:
    env = os.environ.get("NORMA_PROJECT_DIR") or os.environ.get("CLAUDE_PROJECT_DIR")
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


def _undo_ids(entry: Dict[str, Any]) -> set:
    """The items an undo entry changed."""
    return {i for i in [entry.get("added")] + list(entry.get("retired") or []) if i}


ORPHAN_REASON = "ended: the rule it was an exception to ({rid}) is no longer in force"


class Norma:
    def __init__(self, root: Path, guard: Optional[SecretGuard] = None,
                 now: Callable[[], _dt.datetime] = utc_now, session_id: Optional[str] = None,
                 read_only: bool = False):
        self.root = Path(root)
        self._resolved_scope: Optional[str] = None
        self.paths = Paths(self.root)
        self.guard = guard or SecretGuard(self.root)
        self.now = now
        self.session_id = session_id if session_id is not None else os.environ.get("NORMA_SESSION_ID")
        self._md_notes: List[str] = []  # CLAUDE.md lines left as they are in the current change, for the person
        # Set for a prompt that asked not to remember anything or for no file writes: hooks then
        # read, deliver and enforce, but write nothing (no ledger, no journal, no store change).
        self.read_only = read_only

    def _lock(self):
        """The store lock; a read-only instance writes nothing, so it takes none (and creates no lock file)."""
        return contextlib.nullcontext() if self.read_only else locked(self.paths, self.guard)

    # ---- recording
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
        today = now.date().isoformat()
        repo = lifecycle.Repo(self.root)
        try:
            record["conditions"] = lifecycle.prepare_conditions(repo, record["conditions"], today)
        except ValueError as e:
            return {"result": "rejected", "field": "conditions", "reason": str(e)}
        statement = record["statement"]
        waits_for = re.sub(r"(?i)^.*?\buntil\b", "", statement) if re.search(r"(?i)\buntil\b", statement) else ""
        name = None if record["conditions"] else lifecycle.merged_branch_named(repo, waits_for)
        if name:
            return {"result": "rejected", "field": "conditions", "reason": f"the statement waits for branch {name} to merge, "
                    f"but the record has no end condition: add \"conditions\": [{{\"type\": \"branch_merged\", \"branch\": \"{name}\"}}]"}
        self._md_notes = []
        try:
            with self._lock():
                data = load_knowledge(self.paths)
                replaces = (self._lesson_for_cue(record["cue"]) or {}).get("advisory")
                adv = domain.find_item(data["items"], replaces) if replaces else None
                if adv and adv["status"] == "active" and replaces not in record["resolution"]["supersedes"]:
                    # the verified recovery replaces the advisory (the existing recovery path, nothing new to decide)
                    record["resolution"] = dict(record["resolution"], supersedes=record["resolution"]["supersedes"] + [replaces])
                lines = instructions.candidate_lines(self.root)
                self._resolved_scope = None
                refusal = self._unsupported_exception(record, data["items"], lines)
                if refusal:
                    self._mark_unresolved(record["resolution"]["narrows"], True)
                    return refusal
                result, new_items = domain.apply_record(record, data["items"], today,
                                                        now.isoformat(timespec="seconds"), git_head(self.root), lines)
                if result["action"] == "added":
                    item = domain.find_item(new_items, result["item"])
                    item["watch"] = lifecycle.watch_list(repo, item)
                    lesson = self._lesson_for_cue(record["cue"])
                    if lesson:
                        item["evidence"].update(how="a failed command, then a verified recovery in the same session",
                                                failed=lesson["failed"], worked=lesson["worked"])
                    self._md_notes = self.settle_md_edits()  # an interrupted edit is finished before a new one is planned
                    edit = self._plan_md_edit(result, item)
                    if edit:
                        item["projection"]["line_hash"] = instructions.line_hash(edit["after"])
                    # Undo data first (secret-checked), then the store, then the person's file.
                    self._append_undo(dict({"date": today, "added": item["id"],
                                            "retired": [r for r in result["superseded"] if r.startswith("k-")],
                                            "md": {k: edit[k] for k in ("file", "before", "after")} if edit else None},
                                           **({"md_check": True} if edit else {})))
                    data["items"] = new_items
                    save_knowledge(self.paths, data, self.guard)
                    if edit:
                        self._md_notes += self.settle_md_edits()
                        result["md_file"] = edit["file"]
                    projector.reconcile(self.paths, data["items"], self.guard)
                if result["action"] in ("added", "duplicate") and record["cue"]:
                    self._set_cue_state(record["cue"], "resolved")
                if result["action"] in ("added", "duplicate") and record["resolution"]["narrows"]:
                    self._mark_unresolved(record["resolution"]["narrows"], False)
                if result["action"] == "needs_decision":
                    self._note_pending(record, result)
        except instructions.LineChanged:
            return {"result": "rejected", "field": "resolution",
                    "reason": "that CLAUDE.md line changed since it was offered; nothing was changed. Re-run without resolution to see the current lines."}
        except domain.Invalid as e:
            return {"result": "rejected", "field": e.field, "reason": e.message}
        except SecretRejected as e:
            return {"result": "rejected", "field": "record", "reason": str(e)}
        except StoreCorrupt as e:
            return {"result": "error", "reason": str(e) + ". Nothing was changed; run `norma repair` to restore the last good copy."}
        out = self._with_notes(self._describe(result, data["items"], record))
        if self._resolved_scope and out.get("result") == "recorded":
            out["scope_resolved"] = self._resolved_scope
            out["message"] += f" Scope: {self._resolved_scope}."
        return out

    def _mark_unresolved(self, parent_id: Optional[str], unresolved: bool) -> None:
        """An exception the user stated for parent_id was refused (or now recorded). Ids only; under the lock."""
        if not parent_id or self.read_only:
            return
        path = self.paths.local / "unresolved-exceptions.json"
        marks = read_json(path, {}) if path.exists() else {}
        if unresolved == (parent_id in marks):
            return
        if unresolved:
            marks[parent_id] = self.now().date().isoformat()
        else:
            marks.pop(parent_id, None)
        write_json(path, dict(list(marks.items())[-50:]), self.guard)

    # ---- replacement or exception: the user's own words decide
    def note_transcript(self, transcript_path: Any) -> None:
        """Where this session's transcript is, so an exception can be checked against the user's own words
        when one is recorded. Only the path is kept; nothing the user wrote."""
        if self.read_only or not self.session_id or not transcript_path:
            return
        with self._lock():
            ledger = self._ledger()
            if ledger.get("transcript") != str(transcript_path):
                ledger["transcript"] = str(transcript_path)
                self._save_ledger(ledger)

    def _evidence_turns(self, ledger: Dict[str, Any]) -> List[Tuple[str, str]]:
        """The user's turns from the transcript, without those in which they asked not to remember anything
        or for no file writes."""
        return [(pid, text) for pid, text in intent.user_turns(ledger.get("transcript")) if not cues.hold(text)]

    def _note_pending(self, record: Dict[str, Any], result: Dict[str, Any]) -> None:
        """A decision is pending: later retries are judged against the turn that raised it (its prompt id)
        and the user's turns after it. Kept: that prompt's id, nothing else."""
        ledger = self._ledger()
        turns = intent.user_turns(ledger.get("transcript"))
        if not turns:
            return
        pending = ledger.setdefault("pending", {})
        for c in result["candidates"]:
            pending.setdefault(c["id"], {"since": turns[-1][0]})
        ledger["pending"] = dict(list(pending.items())[-20:])
        self._save_ledger(ledger)

    def _unsupported_exception(self, record: Dict[str, Any], items: List[Dict[str, Any]], lines) -> Optional[Dict[str, Any]]:
        parent_id = record["resolution"]["narrows"]
        if not parent_id:
            return None
        ledger = self._ledger()
        all_turns = intent.user_turns(ledger.get("transcript"))
        if not all_turns:  # not a session the hooks follow (setup, tests): nothing to judge by
            return None
        parent = domain.find_item(list(items) + list(lines or []), parent_id) or {}
        pending = (ledger.get("pending") or {}).get(parent_id)
        ids = [pid for pid, _ in all_turns]
        start = ids.index(pending["since"]) if pending and pending["since"] in ids else len(ids) - 1
        allowed = {pid for pid, _ in self._evidence_turns(ledger)}
        turns = [text for pid, text in all_turns[start:] if pid in allowed]
        if intent.supported(turns, record["scope"], parent.get("scope") or {}):
            wider = intent.wider_than_said(turns, record["scope"], parent.get("scope") or {})
            if not wider:
                ref = intent.singular_reference(turns, record["scope"], parent.get("scope") or {}, self.root)
                if ref is None:
                    return None
                path, files = ref
                if len(files) == 1:  # "the README in there", and there is one: exactly that file
                    record["scope"] = dict(record["scope"], paths=[files[0] if q == path else q for q in record["scope"]["paths"]])
                    self._resolved_scope = f"{path} -> {files[0]} (the one file the user's words can mean)"
                    return None
                folder = path.rpartition("/")[0] or "the project root"
                return {"result": "rejected", "field": "scope.paths",
                        "reason": (f"The user referred to one file, and {folder} has {len(files)} that fit: {', '.join(files)}. "
                                   if files else f"The user referred to one file, and none in {folder} fits their words. ")
                                  + "Nothing was changed. Ask the user one question: which file is exempt? Then record "
                                    "that exact path (it may be a file that does not exist yet). A wildcard needs the user's "
                                    "own words for a family of files (\"anything starting with ...\")."}
            return {"result": "rejected", "field": "scope.paths",
                    "reason": f"The user named {wider[1]}, and {wider[0]} would exempt more than that. Nothing was changed. "
                              f"Re-run with \"scope\": {{\"paths\": [\"{wider[1]}\"]}}; use a wider pattern only when the "
                              f"user asks for more than that file."}
        return {"result": "rejected", "field": "resolution.narrows",
                "reason": f"Nothing the user said makes this an exception to {parent_id}: an exception needs the user's own "
                          f"words limiting it (\"only in ...\", \"except ...\", \"just for ...\") and naming where or for whom; "
                          f"a narrower scope chosen on retry is not enough. Nothing was changed. If the user revised "
                          f"{parent_id}, re-run with \"resolution\": {{\"supersedes\": [\"{parent_id}\"]}} and its full scope. "
                          f"If you cannot tell, keep both as they are and ask the user one question: should this replace "
                          f"{parent_id} everywhere it applies, or only in a place or for an audience they name?"}

    # ---- surgical CLAUDE.md edits and undo
    def _plan_md_edit(self, result: Dict[str, Any], item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        new_line = projector.line(item)[2:]
        if result.get("md_line"):
            target = result["md_line"]
            path = self.root / target["file"]
            text = path.read_text(encoding="utf-8")
            after = (target["prefix"] or "- ") + new_line
            instructions.replace_line(text, target["raw"], after)  # raises LineChanged if the line moved on
            return {"file": target["file"], "before": target["raw"], "after": after}
        if result.get("takeover"):
            rel = item["projection"]["file"]
            text = (self.root / rel).read_text(encoding="utf-8")
            before = instructions.managed_line_for(text, result["takeover"])
            if before is None:
                item.pop("projection", None)  # the old line is gone: fall back to a rule file
                return None
            m = instructions.PREFIX.match(before)
            after = (m.group("prefix") if m else "- ") + new_line
            return {"file": rel, "before": before, "after": after}
        return None

    def _undo_entries(self) -> List[Dict[str, Any]]:
        if not self.paths.undo.exists():
            return []
        out = []
        for l in self.paths.undo.read_text(encoding="utf-8").splitlines():
            try:
                out.append(json.loads(l))
            except ValueError:
                continue
        return out

    def _append_undo(self, entry: Dict[str, Any]) -> int:
        entries = self._undo_entries()
        if "undo_of" not in entry and "md_settled" not in entry:
            entry = dict(entry, op=1 + max([e.get("op", 0) for e in entries] or [0]))
            if self.session_id:  # a plain `norma undo` reverts this session's own last change
                entry["session"] = str(self.session_id)[:80]
        entries.append(entry)
        persist(self.paths.undo, "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in entries[-200:]), self.guard)
        return entry.get("op", 0)

    def undo(self, target: Optional[str] = None) -> Dict[str, Any]:
        """Revert one Norma change (the last one, or the one that added/retired `target`).

        A CLAUDE.md edit is reverted line by line, so edits made to the file afterwards are kept;
        if the line Norma wrote was changed by hand, nothing is undone.
        """
        today = self.now().date().isoformat()
        with self._lock():
            self.settle_md_edits()  # an interrupted CLAUDE.md edit is finished first, so it can be reverted
            entries = self._undo_entries()
            done = {e["undo_of"] for e in entries if "undo_of" in e}
            # Journal entries of a rename or a review only follow the item's status; they are not changes to undo.
            live = [e for e in entries if "op" in e and _undo_ids(e) and e["op"] not in done]
            todo = [e for e in live if target is None or target in _undo_ids(e)]
            if target is None and self.session_id:
                own = [e for e in todo if e.get("session") == str(self.session_id)[:80]]
                if not own and todo:
                    last = todo[-1]
                    name = last.get("added") or (last.get("retired") or ["?"])[0]
                    return {"result": "rejected", "reason": f"this session has made no Norma change to undo; the last one "
                            f"(change {last['op']}, {name}) was made in another session. If that is the one meant, run "
                            f"`norma undo {name}`."}
                todo = own
            if not todo:
                return {"result": "rejected", "reason": "nothing to undo"}
            entry = todo[-1]
            # Only a change whose result is still current can be reverted, or an old rule would return beside its
            # replacement.
            later = [e for e in live if e["op"] > entry["op"] and _undo_ids(e) & _undo_ids(entry)]
            if later:
                e = later[-1]
                what = ", ".join(([f"added {e['added']}"] if e.get("added") else []) + [f"retired {r}" for r in e.get("retired", [])])
                return {"result": "rejected", "reason": f"change {entry['op']} was changed again by change {e['op']} ({what}); "
                        f"undo that first (`norma undo {e.get('added') or e['retired'][0]}`), or record the rule as it should "
                        "be now. Nothing was undone."}
            data = load_knowledge(self.paths)
            missing = self._not_checked_out(entry, data["items"])
            if missing:
                name = entry.get("added") or entry["retired"][0]
                return {"result": "rejected", "reason": f"change {entry['op']} cannot be reverted in this checkout: "
                        f"{'; '.join(missing)}. The change was probably made on another branch; switch to the checkout "
                        f"that holds it and run `norma undo {name}` there. Nothing was undone."}
            md = entry.get("md")
            new_text = None
            if md:
                path = self.root / md["file"]
                try:
                    text = path.read_text(encoding="utf-8")
                except OSError:
                    return {"result": "rejected", "reason": f"cannot undo in {md['file']}: this checkout has no such "
                            "file; nothing was undone"}
                try:
                    if md["after"] is None:
                        new_text = instructions.put_back(text, md["before"], md.get("anchor"), md.get("following"),
                                                         md.get("prev"), md.get("next"))
                    else:
                        new_text = instructions.replace_line(text, md["after"], md["before"])
                except instructions.LineChanged as e:
                    return {"result": "rejected", "reason": f"cannot undo in {md['file']}: {e}; nothing was undone"}
            repo = lifecycle.Repo(self.root)
            for rid in entry.get("retired", []):
                item = domain.find_item(data["items"], rid)
                if item and item["status"] == "retired":
                    probe = json.loads(json.dumps(item))
                    ended = lifecycle.check_conditions(repo, probe, today)
                    if ended and ended["event"] == "ended":
                        return {"result": "rejected", "reason": f"{rid} cannot be restored: {ended['reason']}, so it would end "
                                "again at once. If it should still apply, record it again with a new condition."}
            if entry.get("added"):
                item = domain.find_item(data["items"], entry["added"])
                if item and item["status"] == "active":
                    domain.retire(item, "undone", today)
            for rid in entry.get("retired", []):
                item = domain.find_item(data["items"], rid)
                if item and item["status"] == "retired":
                    domain.restore(item, today)
                    # Exceptions moved onto the undone rule go back to the rule it had superseded.
                    for child in data["items"]:
                        if entry.get("added") and child.get("narrows") == entry["added"] and child.get("status") == "active":
                            child["narrows"] = rid
                            child["rev"] += 1
                            child["revisions"].append({"rev": child["rev"], "date": today, "change": f"narrows {rid} again (undo)"})
            self._append_undo({"undo_of": entry["op"], "date": today})
            save_knowledge(self.paths, data, self.guard)
            if md and new_text is not None:
                persist(self.root / md["file"], new_text, self.guard, check=md["before"])
            projector.reconcile(self.paths, data["items"], self.guard)
        return {"result": "undone", "op": entry["op"], "item": entry.get("added"), "restored": entry.get("retired", []),
                "file": md["file"] if md else None}

    @staticmethod
    def _not_checked_out(entry: Dict[str, Any], items: List[Dict[str, Any]]) -> List[str]:
        """What the store in this checkout lacks of the state a change left: its added item active, each item it
        retired still retired. The undo log is machine-local and outlives a branch switch; the store does not."""
        gaps = []
        for rid, want in [(entry.get("added"), "active")] + [(r, "retired") for r in entry.get("retired") or []]:
            item = domain.find_item(items, rid) if rid else None
            if rid and item is None:
                gaps.append(f"{rid} is not in this checkout's .norma/knowledge.json")
            elif item is not None and item["status"] != want:
                gaps.append(f"{rid} is {item['status']} here, not {want}")
        return gaps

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
            first = result["candidates"][0]["id"]
            return {"result": "needs_decision", "candidates": result["candidates"],
                    "message": "Similar knowledge exists. Re-run the same record (same heredoc form, as its own command) adding one of: "
                               f"\"resolution\": {{\"supersedes\": [\"{first}\"]}} if the new knowledge replaces that candidate; "
                               f"\"resolution\": {{\"narrows\": \"{first}\"}} if it is an exception to it (needs a narrower scope); "
                               "\"resolution\": {\"new\": true} if it is unrelated. Use another candidate's id the same way. "
                               "An exception needs the user's own words limiting it to a place or audience; if their words "
                               "don't make clear which applies, change nothing and ask them one question first."}
        item = domain.find_item(items, result["item"])
        where = self.where(item)
        out = {"result": "recorded", "item": item["id"], "statement": item["statement"], "delivered_via": where,
               "message": f"Kept {item['id']} ({where})."}
        if result.get("superseded"):
            out["superseded"] = result["superseded"]
            out["message"] += " Replaced " + ", ".join(result["superseded"]) + "."
        if result.get("kept_conditions"):
            ends = " or ".join(until(c) for c in item["conditions"])
            # Stated as a fact, not a suggestion: Claude tends to act on offered remedies.
            out["message"] += f" Like {result['kept_conditions']}, it applies until {ends}."
        return out

    def where(self, item: Dict[str, Any]) -> str:
        if item.get("kind") == "advisory":
            return "told before the procedure is run again"
        if item.get("projection") and item["id"] in projector.in_claude_md(self.root, [item]):
            return item["projection"]["file"] + " (replaced the outdated line)"
        if projector.projectable(item):
            for name, content in projector.render([i for i in load_knowledge(self.paths)["items"]]).items():
                if item["id"] in content:
                    return ".claude/rules/norma/" + name
        scope = item.get("scope") or {}
        if scope.get("paths") and scope.get("tasks"):
            return "path rule + injected when the task comes up"
        if scope.get("tasks"):
            return "injected when the task comes up"
        if scope.get("commands"):
            return "injected before matching commands"
        return ".norma/knowledge.json"

    # ---- other use cases
    def forget(self, item_id: str) -> Dict[str, Any]:
        today = self.now().date().isoformat()
        with self._lock():
            data = load_knowledge(self.paths)
            item = domain.find_item(data["items"], item_id)
            if item is None or item["status"] not in ("active", "needs-review"):
                return {"result": "rejected", "reason": f"{item_id} is not an active item"}
            self.settle_md_edits()
            self._md_notes = []
            self._retire_with_undo(item, "forgotten at the user's request", today, data["items"])
            save_knowledge(self.paths, data, self.guard)
            self._md_notes += self.settle_md_edits()
            projector.reconcile(self.paths, data["items"], self.guard)
        return self._with_notes({"result": "retired", "item": item_id})

    def _with_notes(self, result: Dict[str, Any]) -> Dict[str, Any]:
        if self._md_notes:
            result["md_conflicts"] = list(self._md_notes)
        return result

    def _retire_with_undo(self, item: Dict[str, Any], reason: str, today: str,
                          items: Optional[List[Dict[str, Any]]] = None) -> bool:
        """Retire an item (recording undo data first); a CLAUDE.md line it lives in is removed after saving (True).
        Its active exceptions end with it, in the same undo entry."""
        md = self._removal(item, "remove")
        children = [c for c in items or [] if c.get("narrows") == item["id"] and c["status"] in ("active", "needs-review")
                    and (reason.startswith("ended") or reason.startswith("forgotten"))]
        self._append_undo(dict({"date": today, "added": None, "retired": [item["id"]] + [c["id"] for c in children],
                                "md": md}, **({"md_check": True} if md else {})))
        domain.retire(item, reason, today)
        for c in children:
            how = "was forgotten" if reason.startswith("forgotten") else "ended"
            domain.retire(c, f"ended: the rule it was an exception to ({item['id']}) {how}", today)
        return md is not None

    def retire_orphans(self) -> List[str]:
        """Retire exceptions whose rule is no longer in force. Undoing their rule's retirement restores them."""
        if self.read_only:
            return []
        today = self.now().date().isoformat()
        with self._lock():
            try:
                data = load_knowledge(self.paths)
            except StoreCorrupt:
                return []
            gone = [i for i in data["items"] if i["status"] in ("active", "needs-review") and domain.orphaned(i, data["items"])]
            for i in gone:
                domain.retire(i, ORPHAN_REASON.format(rid=i["narrows"]), today)
            if gone:
                save_knowledge(self.paths, data, self.guard)
                projector.reconcile(self.paths, data["items"], self.guard)
        return [i["id"] for i in gone]

    # ---- CLAUDE.md lines: planned into the journal, applied by settle_md_edits
    def _norma_line(self, item: Dict[str, Any], verb: str) -> Optional[Tuple[str, str, str]]:
        """(file, text, line) of the CLAUDE.md line Norma wrote for the item. A line a person edited since is left
        alone and reported (None)."""
        proj = item.get("projection") or {}
        if not proj.get("file"):
            return None
        try:
            text = (self.root / proj["file"]).read_text(encoding="utf-8")
        except OSError:
            return None
        raw = instructions.managed_line_for(text, item["id"])
        if raw is None:
            return None
        if proj.get("line_hash") and instructions.line_hash(raw) != proj["line_hash"]:
            self._md_notes.append(f"{proj['file']}: the line of {item['id']} was edited by hand, so Norma did not "
                                  f"{verb} it; it is kept as it is")
            return None
        return proj["file"], text, raw

    def _removal(self, item: Dict[str, Any], verb: str) -> Optional[Dict[str, Any]]:
        found = self._norma_line(item, verb)
        if not found:
            return None
        rel, text, raw = found
        lines = text.split("\n")
        return dict({"file": rel, "before": raw, "after": None}, **instructions.neighbours(lines, lines.index(raw)))

    def _journal_line(self, item: Dict[str, Any], expect: str, md: Dict[str, Any], today: str) -> None:
        """A CLAUDE.md edit that follows the item into `expect`; written before the store, applied after it."""
        self._append_undo({"date": today, "item": item["id"], "expect": expect, "md": md, "md_check": True})

    def _hold_line(self, item: Dict[str, Any], today: str) -> bool:
        """A rule awaiting review leaves CLAUDE.md (it is not an instruction while uncertain); its place is kept
        in the store so confirming it puts it back."""
        md = self._removal(item, "take out while it awaits review")
        if not md:
            return False
        m = instructions.PREFIX.match(md["before"])
        item["projection"]["held"] = dict({k: md[k] for k in ("anchor", "following", "prev", "next")},
                                          prefix=m.group("prefix") if m else "- ")
        self._journal_line(item, "needs-review", md, today)
        return True

    def _return_line(self, item: Dict[str, Any], today: str) -> None:
        """A confirmed rule goes back to its place in CLAUDE.md, or to a rule file if that place is gone."""
        proj = item.get("projection") or {}
        held = proj.pop("held", None)
        if held is None:
            return
        after = held.pop("prefix", "- ") + projector.line(item)[2:]
        try:
            text = (self.root / proj["file"]).read_text(encoding="utf-8")
            instructions.put_back(text, after, held["anchor"], held["following"], held.get("prev"), held.get("next"))
        except (OSError, instructions.LineChanged):
            item.pop("projection", None)
            return
        proj["line_hash"] = instructions.line_hash(after)
        self._journal_line(item, "active", dict({"file": proj["file"], "before": None, "after": after}, **held), today)

    def _rewrite_line(self, item: Dict[str, Any], found: Optional[Tuple[str, str, str]], today: str) -> bool:
        if not found:
            return False
        rel, _, raw = found
        m = instructions.PREFIX.match(raw)
        after = (m.group("prefix") if m else "- ") + projector.line(item)[2:]
        item["projection"]["line_hash"] = instructions.line_hash(after)
        self._journal_line(item, "active", {"file": rel, "before": raw, "after": after}, today)
        return True

    def settle_md_edits(self) -> List[str]:
        """Under the lock: the one path that changes CLAUDE.md lines. Applies each journalled edit that has no settled
        mark, in order, each against the file as the edits before it left it, so edits to one file compose. An edit
        is completed when the line is still as planned, recognised when it already landed (an interrupted run), and
        kept when a person changed the line meanwhile (returned once, as a conflict). A second run changes nothing."""
        if self.read_only:
            return []
        try:
            items = load_knowledge(self.paths)["items"]
        except StoreCorrupt:
            return []
        entries = self._undo_entries()
        done = {e["undo_of"] for e in entries if "undo_of" in e}
        settled = {e["md_settled"] for e in entries if "md_settled" in e}
        today = self.now().date().isoformat()
        conflicts = []
        for e in entries:
            md, op = e.get("md"), e.get("op")
            if not e.get("md_check") or not md or op is None or op in settled or op in done:
                continue
            state, new_text = self._md_settlement(e, md, items)
            if new_text is not None:
                try:
                    persist(self.root / md["file"], new_text, self.guard, check=md["after"] or "")
                except SecretRejected:
                    state = "withheld"
            if state in ("conflict", "withheld"):
                conflicts.append(f"{md['file']}: a change to the line of {self._md_subject(e)[0]} could not be made "
                                 f"because the line or the lines around it were changed by hand; it is kept as it is"
                                 if state == "conflict" else f"{md['file']}: an interrupted change was withheld (possible secret)")
            self._append_undo({"md_settled": op, "state": state, "date": today})
        return conflicts

    @staticmethod
    def _md_subject(entry: Dict[str, Any]) -> Tuple[str, str]:
        """The item a journalled edit follows, and the status that item must still have for the edit to apply."""
        if entry.get("added"):
            return entry["added"], "active"
        if entry.get("retired"):
            return entry["retired"][0], "retired"
        return entry.get("item") or "?", entry.get("expect") or "?"

    def _md_settlement(self, entry: Dict[str, Any], md: Dict[str, Any], items: List[Dict[str, Any]]):
        rid, expect = self._md_subject(entry)
        item = domain.find_item(items, rid)
        if item is None or item["status"] != expect:
            return "obsolete", None
        try:
            text = (self.root / md["file"]).read_text(encoding="utf-8")
        except OSError:
            return "conflict", None
        lines = text.split("\n")
        if md["before"] is None:  # a confirmed rule's line goes back to its place
            if md["after"] in lines:
                return "landed", None
            try:
                return "finished", instructions.put_back(text, md["after"], md.get("anchor"), md.get("following"),
                                                         md.get("prev"), md.get("next"))
            except instructions.LineChanged:
                return "conflict", None
        if md["after"] is not None:  # a replacement: the new line takes the old one's place
            if md["after"] in lines:
                return "landed", None
            if lines.count(md["before"]) == 1:
                return "finished", instructions.replace_line(text, md["before"], md["after"])
            return "conflict", None
        # a removal (forget, end, review): the line goes
        if lines.count(md["before"]) == 1:
            return "finished", instructions.replace_line(text, md["before"], None)
        if md["before"] not in lines and instructions.managed_line_for(text, rid) is None:
            return "landed", None
        return "conflict", None

    # ---- lifecycle: conditions and stale references
    def has_conditions(self) -> bool:
        try:
            items = load_knowledge(self.paths)["items"]
        except StoreCorrupt:
            return False
        return any(i.get("conditions") and i["status"] in ("active", "needs-review") for i in items)

    def check_lifecycle(self, targets: bool = True) -> List[Dict[str, Any]]:
        if self.read_only:
            return []
        """Evaluate conditions (and, with `targets`, moved files) and apply what they decide.

        Each event happens once: an ended item is retired, a moved reference is rewritten, an
        uncertain one goes to needs-review, and a note is recorded so it is not repeated.
        """
        today = self.now().date().isoformat()
        if not targets and not self.has_conditions():
            return []
        repo = lifecycle.Repo(self.root)
        events: List[Dict[str, Any]] = []
        with self._lock():
            try:
                data = load_knowledge(self.paths)
            except StoreCorrupt:
                return []
            notes = self.settle_md_edits()  # an interrupted edit lands before new ones are planned from the file
            before = json.dumps(data, sort_keys=True)
            self._md_notes = []
            for item in data["items"]:
                if item["status"] not in ("active", "needs-review"):
                    continue
                ev = lifecycle.check_conditions(repo, item, today)
                if ev is None and targets and item["status"] == "active":
                    ev = lifecycle.check_targets(repo, item)
                if ev is None:
                    continue
                journalled = False
                if ev["event"] == "ended":
                    journalled = self._retire_with_undo(item, "ended: " + ev["reason"], today, data["items"])
                elif ev["event"] == "review" and item["status"] == "active":
                    item["status"] = "needs-review"
                    item["status_reason"] = ev["reason"]
                    item["rev"] += 1
                    item["revisions"].append({"rev": item["rev"], "date": today, "change": "needs review: " + ev["reason"]})
                    journalled = self._hold_line(item, today)
                elif ev["event"] == "updated":
                    found = self._norma_line(item, "update")
                    lifecycle.rewrite_reference(item, ev["old"], ev["new"], repo, today)
                    journalled = self._rewrite_line(item, found, today)
                    ev["statement"] = item["statement"]
                if journalled:
                    ev["md_file"] = item["projection"]["file"]
                events.append(ev)
            if json.dumps(data, sort_keys=True) != before:
                save_knowledge(self.paths, data, self.guard)
                notes += self.settle_md_edits()
                projector.reconcile(self.paths, data["items"], self.guard)
        for note in dict.fromkeys(self._md_notes + notes):
            events.append({"event": "conflict", "reason": note})
        return events

    def _set_status(self, item_id: str, allowed: tuple, apply: Callable[[Dict[str, Any], str], None]) -> Optional[str]:
        today = self.now().date().isoformat()
        with self._lock():
            data = load_knowledge(self.paths)
            item = domain.find_item(data["items"], item_id)
            if item is None or item["status"] not in allowed:
                return None
            self.settle_md_edits()
            self._md_notes = []
            self._items = data["items"]
            apply(item, today)
            save_knowledge(self.paths, data, self.guard)
            self._md_notes += self.settle_md_edits()
            projector.reconcile(self.paths, data["items"], self.guard)
        return item_id

    def confirm(self, item_id: str) -> Dict[str, Any]:
        """The user confirmed a needs-review item still holds as written."""
        try:
            found = domain.find_item(load_knowledge(self.paths)["items"], item_id)
        except StoreCorrupt as e:
            return {"result": "error", "reason": str(e)}
        if found and found.get("kind") == "advisory":
            return {"result": "rejected", "reason": f"{item_id} is an advisory: only a verified recovery becomes a procedure"}
        def apply(item: Dict[str, Any], today: str) -> None:
            item["status"] = "active"
            item.pop("status_reason", None)
            item["watch"] = lifecycle.watch_list(lifecycle.Repo(self.root), item)
            item["evidence"]["commit"] = git_head(self.root) or item["evidence"].get("commit")
            item["rev"] += 1
            item["revisions"].append({"rev": item["rev"], "date": today, "change": "confirmed after review"})
            self._return_line(item, today)
        done = self._set_status(item_id, ("needs-review",), apply)
        if not done:  # an active lesson Norma observed: the user confirms it, so it may guard

            def confirm_observed(item: Dict[str, Any], today: str) -> None:
                if item["source"]["speaker"] == "observed" and not item.get("confirmed"):
                    item["confirmed"] = today
                    item["rev"] += 1
                    item["revisions"].append({"rev": item["rev"], "date": today, "change": "confirmed by the user"})
            done = self._set_status(item_id, ("active",), confirm_observed)
        return self._with_notes({"result": "confirmed", "item": item_id}) if done else {"result": "rejected", "reason": f"{item_id} is not waiting for review"}

    def end(self, item_id: str) -> Dict[str, Any]:
        """The user said the item's condition is met."""
        done = self._set_status(item_id, ("active", "needs-review"),
                                lambda item, today: self._retire_with_undo(item, "ended: the user said it no longer applies", today, self._items))
        return self._with_notes({"result": "ended", "item": item_id}) if done else {"result": "rejected", "reason": f"{item_id} is not an active item"}

    def reconcile(self, force: bool = False) -> Dict[str, List[str]]:
        with self._lock():
            md_conflicts = self.settle_md_edits()
            report = projector.reconcile(self.paths, load_knowledge(self.paths)["items"], self.guard, force=force)
            report["md_conflicts"] = md_conflicts
            return report

    def repair(self) -> str:
        with self._lock():
            msg = repair(self.paths, self.guard)
            projector.reconcile(self.paths, load_knowledge(self.paths)["items"], self.guard)
            return msg

    def status(self) -> str:
        try:
            items = load_knowledge(self.paths)["items"]
        except StoreCorrupt as e:
            return f"Norma: {e}. Run `norma repair`."
        act = domain.active(items)
        review = [i for i in items if i["status"] == "needs-review"]
        waiting = [i for i in items if i["status"] == "active" and domain.suspended(i, items)]
        retired = [i for i in items if i["status"] == "retired" or (i["status"] == "active" and domain.orphaned(i, items))]
        lines = [f"Norma: {len(act)} active, {len(review)} needs review, {len(retired)} retired "
                 f"({self.paths.knowledge.relative_to(self.root)})."]
        for i in act:
            lines.append(f"  {i['id']} [{i['kind']}] {i['statement']}  -> {self.where(i)}"
                         + ("  [checked on commits]" if i.get("staged_check") else ""))
        for i in review:
            lines.append(f"  {i['id']} NEEDS REVIEW ({i.get('status_reason')}): {i['statement']}")
        for i in waiting:
            lines.append(f"  {i['id']} waits for {i['narrows']} (an exception to it, in force again once it is confirmed): {i['statement']}")
        cues = self._ledger().get("cues", [])
        if cues:
            counts: Dict[str, int] = {}
            for c in cues:
                counts[c["state"]] = counts.get(c["state"], 0) + 1
            lines.append("  cues this session: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
        return "\n".join(lines)

    # ---- cue ledger (local, per session, never holds prompt text)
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
        if path is not None and not self.read_only:
            write_json(path, ledger, self.guard)

    def open_cue(self, label: str, prompt_id: Optional[str], lesson: Optional[Dict[str, str]] = None) -> str:
        with self._lock():
            return self._open_cue(label, prompt_id, lesson)

    def _open_cue(self, label: str, prompt_id: Optional[str], lesson: Optional[Dict[str, str]] = None) -> str:
        ledger = self._ledger()
        n = ledger.get("next", 1)
        cue = {"id": f"c{n}", "label": label, "prompt_id": (prompt_id or "")[:64], "created": int(time.time()),
               "state": "open", "reminded": False}
        if lesson:
            cue["lesson"] = lesson
        ledger.setdefault("cues", []).append(cue)
        ledger["next"] = n + 1
        self._save_ledger(ledger)
        return cue["id"]

    def _lesson_for_cue(self, cue_id: Optional[str]) -> Optional[Dict[str, str]]:
        for c in self._ledger().get("cues", []) if cue_id else []:
            if c["id"] == cue_id and c.get("lesson"):
                return c["lesson"]
        return None

    # ---- failure journal (session ledger; metadata only, never output)
    def _safe_cmd(self, sig: Dict[str, Any]) -> str:
        found = self.guard.findings(sig["cmd"])
        if not found:
            return sig["cmd"]
        return (f"[command withheld: it matched {', '.join(sorted(set(found)))}] ("
                + " ".join(sig["goal"] + sig["area"]) + ")")

    def observe_failure(self, command: str, code: Optional[int], prompt_id: Optional[str] = None) -> None:
        if self.read_only:
            return None
        sig = failures.signature(command, self.root)
        if sig is None:
            return
        sig["cmd"] = self._safe_cmd(sig)
        with self._lock():
            ledger = self._ledger()
            journal = ledger.setdefault("failures", [])
            for f in journal:
                if f["cmd"] == sig["cmd"]:
                    f["n"] += 1
                    f["exit"] = code
                    break
            else:
                journal.append({"cmd": sig["cmd"], "goal": sig["goal"], "area": sig["area"], "exit": code, "n": 1,
                                "prompt_id": (prompt_id or "")[:64], "at": int(time.time())})
            ledger["failures"] = journal[-failures.MAX_PENDING:]
            self._save_ledger(ledger)

    # ---- advisories: a procedure that keeps failing, no recovery known
    def _tally_path(self) -> Path:
        return self.paths.local / "failure-tally.json"

    def observe_procedure_failure(self, command: str, code: Optional[int], output: str, event_id: Optional[str],
                                  verdict: bool = False) -> Optional[str]:
        """A verified failure of a task step (a known non-zero exit, or the runner's own verdict when `verdict`).
        Counted once per event across sessions; two of the same procedure in the same scope keep one advisory.
        Returns the advisory id when one was created. The output is read for its kind, never kept."""
        if self.read_only or (code is None and not verdict) or code == 0:
            return None
        sig = failures.signature(command, self.root)
        if sig is None or not sig["verified"] or advisory.disqualified(code, output):
            return None
        safe = self._safe_cmd(sig)
        if safe != sig["cmd"]:
            return None  # a command holding a secret is journaled without it, and never advised
        now = self.now()
        # A short hash of the run's id: Claude Code's tool use ids look like tokens, and nothing token-like is stored.
        event = hashlib.sha256((event_id or f"{self.session_id}:{sig['cmd']}:{int(time.time())}").encode()).hexdigest()[:12]
        with self._lock():
            tally = read_json(self._tally_path(), {}) if self._tally_path().exists() else {}
            procs = tally.setdefault("procedures", {})
            key = advisory.procedure_key(sig)
            proc = procs.setdefault(key, {"key": key, "cmd": sig["cmd"], "goal": sig["goal"], "area": sig["area"], "events": []})
            if any(e["id"] == event for e in proc["events"]):
                return None  # the same run reported twice
            proc["cmd"] = sig["cmd"]  # the latest way it was run
            proc["events"] = (proc["events"] + [{"id": event, "session": (self.session_id or "")[:64], "exit": code,
                                                 "cause": advisory.cause(output), "date": now.date().isoformat()}])[-20:]
            tally["procedures"] = dict(list(procs.items())[-50:])
            write_json(self._tally_path(), tally, self.guard)
            if len(proc["events"]) < advisory.THRESHOLD:
                return None
            return self._keep_advisory(proc, now)

    def _keep_advisory(self, proc: Dict[str, Any], now: _dt.datetime) -> Optional[str]:
        """Create or refresh the one advisory for this procedure (under the lock)."""
        data = load_knowledge(self.paths)
        today = now.date().isoformat()
        events = proc["events"]
        evidence = {"how": "observed: repeated verified failures, no verified recovery", "procedure": proc["cmd"],
                    "goal": proc["goal"], "area": proc["area"], "failures": len(events),
                    "sessions": len({e["session"] for e in events}), "exits": [e["exit"] for e in events],
                    "causes": [e["cause"] for e in events], "first": events[0]["date"], "last": events[-1]["date"]}
        evidence["key"] = proc["key"]
        same = [i for i in data["items"] if i.get("kind") == "advisory" and (i.get("evidence") or {}).get("key") == proc["key"]]
        if any(i["status"] == "retired" and "forgotten" in (i.get("status_reason") or "") for i in same):
            return None  # the user dismissed it
        live = next((i for i in same if i["status"] == "active"), None)
        if live:
            live["evidence"] = evidence  # the count grows; the revision does not (it is not delivered again)
            save_knowledge(self.paths, data, self.guard)
            return None
        recovered = [i for i in domain.active(data["items"]) if i.get("kind") != "advisory" and (i.get("evidence") or {}).get("failed")
                     and advisory.procedure_key(dict(proc, cmd=i["evidence"]["failed"])) == proc["key"]]
        if recovered:
            return None  # a verified recovery is already known: the lesson says what to run
        where = f" in {', '.join(proc['area'])}" if proc["area"] else ""
        statement = f"`{proc['cmd']}`{where} keeps failing; no replacement procedure is verified."
        item_id = domain.new_item_id(statement, now.isoformat(timespec="seconds"), {i["id"] for i in data["items"]})
        item = {"id": item_id, "kind": "advisory", "statement": statement, "rationale": None,
                "source": {"speaker": "observed", "date": today}, "scope": {}, "conditions": [], "targets": [],
                "evidence": evidence, "guard": None, "enforcement": None, "status": "active", "rev": 1,
                "revisions": [{"rev": 1, "date": today, "change": f"created from {len(events)} verified failures"}]}
        self._append_undo({"date": today, "added": item_id, "retired": [], "md": None})
        data["items"].append(item)
        save_knowledge(self.paths, data, self.guard)
        return item_id

    def _active_advisories(self) -> List[Dict[str, Any]]:
        try:
            return [i for i in domain.active(load_knowledge(self.paths)["items"]) if i.get("kind") == "advisory"]
        except StoreCorrupt:
            return []

    def _advisory_success(self, sig: Dict[str, Any], prompt_id: Optional[str]) -> Optional[Dict[str, str]]:
        """The advised procedure worked: retire the advisory. Another command worked for the same task: offer
        the lesson (which replaces the advisory when recorded). Anything else leaves it alone."""
        for adv in self._active_advisories():
            ev = adv["evidence"]
            if advisory.same_procedure(adv, sig):
                today = self.now().date().isoformat()
                with self._lock():
                    data = load_knowledge(self.paths)
                    item = domain.find_item(data["items"], adv["id"])
                    if item and item["status"] == "active":
                        self._append_undo({"date": today, "added": None, "retired": [adv["id"]], "md": None})
                        domain.retire(item, f"the procedure worked on {today}", today)
                        save_knowledge(self.paths, data, self.guard)
                    tally = read_json(self._tally_path(), {}) if self._tally_path().exists() else {}
                    tally.get("procedures", {}).pop(ev.get("key", ""), None)
                    write_json(self._tally_path(), tally, self.guard)
                return None
            if advisory.same_goal(adv, sig):
                with self._lock():
                    lesson = {"failed": ev["procedure"], "worked": sig["cmd"], "advisory": adv["id"]}
                    cue_id = self._open_cue("lesson", prompt_id, lesson)
                return dict(lesson, cue=cue_id)
        return None

    def _steps(self, command: str) -> List[Dict[str, Any]]:
        """Signatures of every task step in a command line (each with the `cd` before it), not only the last one:
        a retry chained with other commands is still a retry."""
        texts, _ = failures.split_shell(command)
        sigs, cd = [], None
        for text in texts:
            words = text.split()
            if not words:
                continue
            if words[0] == "cd":
                cd = text.strip()
                continue
            sig = failures.signature(f"{cd} && {text.strip()}" if cd else text, self.root)
            if sig:
                sig["cmd"] = self._safe_cmd(sig)
                sigs.append(sig)
        return sigs

    def advise_before(self, command: str) -> Optional[str]:
        """The advisory text when this command runs an advised procedure and this session has not heard it yet."""
        sigs = self._steps(command) if command else []
        if not sigs:
            return None
        for adv in self._active_advisories():
            if not any(advisory.same_procedure(adv, sig) for sig in sigs):
                continue
            with self._lock():
                ledger = self._ledger()
                told = ledger.setdefault("advised", [])
                if adv["id"] in told:
                    return None
                told.append(adv["id"])
                self._save_ledger(ledger)
            return advisory.text(adv, self.root)
        return None

    @staticmethod
    def _note_outcome(ledger: Dict[str, Any], cmd: str, outcome: str) -> None:
        ledger["outcomes"] = (ledger.get("outcomes", []) + [{"cmd": cmd, "outcome": outcome}])[-failures.MAX_PENDING:]

    def observe_success(self, command: str, prompt_id: Optional[str] = None) -> Optional[Dict[str, str]]:
        """A command succeeded: clear a retried failure, or pair a recovery with its failure."""
        if self.read_only:
            return None
        sig = failures.signature(command, self.root)
        if sig is None or not sig["verified"]:
            return None  # a success only counts when the exit status is the task step's own
        sig["cmd"] = self._safe_cmd(sig)
        offered = self._advisory_success(sig, prompt_id)
        if offered:
            return offered
        if not self._ledger().get("failures"):
            return None
        with self._lock():
            ledger = self._ledger()
            journal = ledger.get("failures", [])
            retried = [f for f in journal if f["cmd"] == sig["cmd"]]
            if retried:  # the same command worked when run again: a transient failure, nothing to learn
                ledger["failures"] = [f for f in journal if f not in retried]
                self._note_outcome(ledger, sig["cmd"], f"worked on retry after {retried[0]['n']} failure(s): transient, nothing learned")
                self._save_ledger(ledger)
                return None
            match = next((f for f in reversed(journal) if failures.same_task(f, sig)), None)
            if match is None:
                return None
            ledger["failures"] = [f for f in journal if f is not match]
            self._note_outcome(ledger, match["cmd"], f"recovered by {sig['cmd']}: lesson offered")
            self._save_ledger(ledger)
            lesson = {"failed": match["cmd"], "worked": sig["cmd"]}
            cue_id = self._open_cue("lesson", prompt_id, lesson)
        return dict(lesson, cue=cue_id)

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
        with self._lock():
            for cid in cue_ids:
                if domain.CUE_ID.match(cid) and self._set_cue_state(cid, "dismissed"):
                    done.append(cid)
        return {"result": "dismissed", "cues": done}

    def cues_to_remind(self) -> List[Dict[str, Any]]:
        """Bounded reminders: each open cue is reminded once; an open cue already reminded lapses."""
        with self._lock():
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

    # ---- delivery ledger and the first-write gate
    def mark_loaded(self, file_path: str) -> None:
        """An instruction file entered this session's context: note it and the rules in it."""
        path = Path(file_path)
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            text = ""
        ids = set(MANAGED_ID.findall(text))
        if path.parent != self.paths.rules and not ids:
            return
        try:
            revs = {i["id"]: i["rev"] for i in load_knowledge(self.paths)["items"] if i["id"] in ids}
        except StoreCorrupt:
            revs = {}
        with self._lock():
            ledger = self._ledger()
            if path.parent == self.paths.rules and path.name not in ledger.setdefault("loaded", []):
                ledger["loaded"].append(path.name)
            seen = ledger.setdefault("seen", {})
            for item_id, rev in revs.items():
                seen[item_id] = max(rev, seen.get(item_id, 0))
            self._save_ledger(ledger)

    def corrections(self) -> List[Dict[str, Any]]:
        """Rules this session had in context that have since ended, changed or become uncertain.

        Each change is reported once, to each session that saw the rule, whichever session or
        command caused it; a session that never saw the rule is not told anything.
        """
        try:
            items = load_knowledge(self.paths)["items"]
        except StoreCorrupt:
            return []
        out = []
        with self._lock():
            ledger = self._ledger()
            seen = ledger.get("seen") or {}
            for item_id, rev in list(seen.items()):
                item = domain.find_item(items, item_id)
                if item is None or item["rev"] <= rev:
                    continue
                change = {"item": item_id, "statement": item["statement"], "status": item["status"],
                          "reason": item.get("status_reason", ""), "line": projector.line(item)}
                if item.get("superseded_by"):
                    new = domain.find_item(items, item["superseded_by"])
                    if new is not None and new["status"] == "active":
                        change["replacement"] = projector.line(new)
                        seen[new["id"]] = new["rev"]
                out.append(change)
                if item["status"] == "active":
                    seen[item_id] = item["rev"]
                else:
                    del seen[item_id]
            if out:
                self._save_ledger(ledger)
        return out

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
        with self._lock():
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
                ledger.setdefault("seen", {})[item["id"]] = item["rev"]
                due.append(item)
            if due:
                self._save_ledger(ledger)
        return due

    # ---- guards: deterministic enforcement
    ATTEMPTS_TO_BLOCK = 2

    @staticmethod
    def _h(text: str) -> str:
        return hashlib.sha1(text.encode()).hexdigest()[:12]

    def check_guards(self, tool_name: str, tool_input: Dict[str, Any], cwd: Any, prompt_id: Optional[str] = None,
                     tool_use_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Decide on a tool call that breaks an enforceable rule: remind (allowed) or block.

        The first distinct attempt is a reminder; the second escalates the rule to blocking (a
        Revision on the item). A repeated hook event for the same tool call, or the same action
        again within one prompt, is not a new attempt; a blocked action never counts. Only hashes
        and counts are kept, locally, never the command.
        """
        act = enforce.action(tool_name, tool_input or {}, cwd, self.root)
        if act is None or not (act["commands"] or act["writes"]):
            return None
        try:
            if not enforce.violations(load_knowledge(self.paths)["items"], act, self.root):
                return None
        except StoreCorrupt:
            return None
        today = self.now().date().isoformat()
        event = self._h("event|" + tool_use_id) if tool_use_id else None
        attempts_path = self.paths.local / "attempts.json"
        with self._lock():
            data = load_knowledge(self.paths)
            attempts = read_json(attempts_path, {})
            result: Optional[Dict[str, Any]] = None
            escalated = False
            for item in enforce.violations(data["items"], act, self.root):
                rec = attempts.setdefault(item["id"], {"count": 0, "keys": [], "events": {}})
                if event and event in rec["events"]:
                    decision = rec["events"][event]  # the same tool call, seen again: same answer, no count
                elif item.get("enforcement") == "block" or self.read_only:
                    decision = "block" if item.get("enforcement") == "block" else "remind"
                else:
                    key = self._h(f"{item['id']}|{act['key']}|{prompt_id or ''}")
                    if key not in rec["keys"]:
                        rec["keys"] = (rec["keys"] + [key])[-50:]
                        rec["count"] += 1
                    decision = "remind"
                    if rec["count"] >= self.ATTEMPTS_TO_BLOCK:
                        item["enforcement"] = "block"
                        item["rev"] += 1
                        item["revisions"].append({"rev": item["rev"], "date": today,
                                                  "change": f"escalated to blocking after {rec['count']} distinct attempts"})
                        escalated = True
                        decision = "block"
                if event and not self.read_only:
                    rec["events"][event] = decision
                    rec["events"] = dict(list(rec["events"].items())[-50:])
                found = {"decision": decision, "item": item, "attempt": rec["count"], "action": act["kind"]}
                if result is None or (decision == "block" and result["decision"] != "block"):
                    result = found
            if not self.read_only:
                write_json(attempts_path, attempts, self.guard)
                if escalated:
                    save_knowledge(self.paths, data, self.guard)
                    projector.reconcile(self.paths, data["items"], self.guard)
                if result and result["decision"] == "remind":  # the reminder puts the rule in context
                    ledger = self._ledger()
                    key = f"{result['item']['id']}@{result['item']['rev']}"
                    if key not in ledger.setdefault("injected", []):
                        ledger["injected"].append(key)
                    ledger.setdefault("seen", {})[result["item"]["id"]] = result["item"]["rev"]
                    self._save_ledger(ledger)
        return result

    def enforce(self, item_id: str) -> Dict[str, Any]:
        """The user asked for a guarded rule to block from now on (this also confirms an observed one)."""
        try:
            item = domain.find_item(load_knowledge(self.paths)["items"], item_id)
        except StoreCorrupt as e:
            return {"result": "error", "reason": str(e)}
        if item is None or item["status"] != "active":
            return {"result": "rejected", "reason": f"{item_id} is not an active item"}
        if item.get("kind") == "advisory":
            return {"result": "rejected", "reason": f"{item_id} is an advisory (observed failures, no verified fix): it cannot block anything"}
        if not item.get("guard"):
            return {"result": "rejected", "reason": f"{item_id} has no guard: record it again with \"guard\" "
                    "({\"commands\": [...]} or {\"paths\": [...]}) and \"block\": true"}

        def apply(it: Dict[str, Any], today: str) -> None:
            it["enforcement"] = "block"
            if it["source"]["speaker"] == "observed":
                it["confirmed"] = today
            it["rev"] += 1
            it["revisions"].append({"rev": it["rev"], "date": today, "change": "blocking at the user's request"})
        self._set_status(item_id, ("active",), apply)
        return {"result": "enforced", "item": item_id}

    PROSE_EXCEPTION = re.compile(r"\b(except|exception|exempt|other than|apart from|can still|may still)\b", re.I)

    def enable_check(self, item_id: str, no_exception: bool = False) -> Dict[str, Any]:
        """The user asked for a file restriction to be checked on commits too (`norma check --staged`). Kept pending
        while an exception the user stated is not recorded: refused, unresolved, or only in the rule's wording, which
        the check does not read. no_exception: the user said there is none."""
        try:
            items = load_knowledge(self.paths)["items"]
        except StoreCorrupt as e:
            return {"result": "error", "reason": str(e)}
        item = domain.find_item(items, item_id)
        if item is None:
            return {"result": "rejected", "reason": f"{item_id} is not an active item"}
        why = ineligible(item)
        if why:
            return {"result": "rejected", "reason": why}
        exceptions = [i for i in items if i.get("status") == "active" and i.get("narrows") == item_id]
        marks_path = self.paths.local / "unresolved-exceptions.json"
        refused = item_id in (read_json(marks_path, {}) if marks_path.exists() else {})
        in_prose = bool(self.PROSE_EXCEPTION.search(item["statement"])) and not exceptions
        if (refused or in_prose) and not no_exception:
            how = ("an exception the user stated for it was refused and is not recorded" if refused else
                   "its wording mentions an exception, but no exception is recorded, and the commit check reads only "
                   "recorded exceptions, not the rule's wording")
            return {"result": "pending", "item": item_id,
                    "reason": f"Not enabled yet: {how}. Record the exception as its own record (\"resolution\": "
                              f"{{\"narrows\": \"{item_id}\"}}, the exact path the user means), or ask the user one question "
                              f"about which files are exempt; then run `norma enable-check {item_id}` again. If the user "
                              f"says there is no exception, run `norma enable-check {item_id} --no-exception`."}
        summary = {"item": item_id, "protects": (item.get("guard") or {}).get("paths", []),
                   "exceptions": [{"item": e["id"], "paths": (e.get("scope") or {}).get("paths", [])} for e in exceptions]}
        described = (f"{item_id} protects {', '.join(summary['protects'])}; exceptions the check applies: "
                     + (", ".join(f"{', '.join(e['paths'])} ({e['item']})" for e in summary["exceptions"]) or "none"))
        if item.get("staged_check"):
            return dict(summary, result="unchanged", reason=f"{item_id} is already checked on commits", message=described)

        def apply(it: Dict[str, Any], today: str) -> None:
            it["staged_check"] = True
            it["rev"] += 1
            it["revisions"].append({"rev": it["rev"], "date": today, "change": "checked on staged commits at the user's request"})
        if not self._set_status(item_id, ("active",), apply):
            return {"result": "rejected", "reason": f"{item_id} is not an active item"}
        if no_exception:
            with self._lock():
                self._mark_unresolved(item_id, False)
        return dict(summary, result="enabled", message=described + ".",
                    next=f"stage or commit {self.paths.knowledge.relative_to(self.root)}, then run `norma check --staged`")

    def disable_check(self, item_id: str) -> Dict[str, Any]:
        def apply(it: Dict[str, Any], today: str) -> None:
            it.pop("staged_check", None)
            it["rev"] += 1
            it["revisions"].append({"rev": it["rev"], "date": today, "change": "no longer checked on staged commits"})
        try:
            item = domain.find_item(load_knowledge(self.paths)["items"], item_id)
        except StoreCorrupt as e:
            return {"result": "error", "reason": str(e)}
        if item is None or not item.get("staged_check"):
            return {"result": "rejected", "reason": f"{item_id} is not checked on commits"}
        self._set_status(item_id, (item["status"],), apply)
        return {"result": "disabled", "item": item_id,
                "next": f"stage or commit {self.paths.knowledge.relative_to(self.root)} for commits to stop being checked"}

    def _deliver(self, wanted: Callable[[Dict[str, Any]], bool]) -> List[Dict[str, Any]]:
        """Active items selected by `wanted` that are not in context yet; marks them delivered.

        Delivery is tracked per item revision, so a revised item is delivered again.
        """
        try:
            items = load_knowledge(self.paths)["items"]
        except StoreCorrupt:
            return []
        files = projector.files_by_item(items)
        with self._lock():
            ledger = self._ledger()
            loaded = set(ledger.get("loaded", []))
            injected = ledger.setdefault("injected", [])
            due = []
            for item in domain.active(items):
                key = f"{item['id']}@{item['rev']}"
                if key in injected or key in ledger.get("deferred", []) or files.get(item["id"]) in loaded or not wanted(item):
                    continue
                injected.append(key)
                ledger.setdefault("seen", {})[item["id"]] = item["rev"]
                due.append(item)
            if due:
                self._save_ledger(ledger)
        return due

    def deliver_for_prompt(self, prompt: str) -> List[Dict[str, Any]]:
        def wanted(i: Dict[str, Any]) -> bool:
            scope = i.get("scope") or {}
            paths = scope.get("paths", [])
            tasks = scope.get("tasks") or {}
            if paths and area_words(paths):
                # An area rule reaches a request that names its area and its subject ("a hook in billing"),
                # before a destination is chosen; naming the area alone ("the billing README") is not enough.
                subject = topic_words(i["statement"], tasks.get("triggers", []), paths)
                return area_mentioned(paths, prompt) and task_matches(
                    {"triggers": sorted(subject), "exclude": tasks.get("exclude", [])}, prompt)
            return bool(tasks) and task_matches(tasks, prompt)
        return self._deliver(wanted)

    def deliver_for_command(self, command: str, cwd: Any = None) -> List[Dict[str, Any]]:
        act = enforce.action("Bash", {"command": command}, cwd, self.root)

        def wanted(i: Dict[str, Any]) -> bool:
            patterns = (i.get("scope") or {}).get("commands")
            return bool(patterns) and (command_matches(patterns, command) or enforce.command_matches(patterns, act, self.root))
        return self._deliver(wanted)

    def reset_delivery(self) -> None:
        """After compaction the context no longer holds what was delivered, so deliver again."""
        with self._lock():
            ledger = self._ledger()
            if ledger:
                for key in ("loaded", "injected", "deferred", "seen"):
                    ledger.pop(key, None)
                self._save_ledger(ledger)

    def prune_sessions(self) -> None:
        """Drop ledgers of sessions idle past the TTL, under the lock like every other write."""
        if self.read_only or not self.paths.sessions.is_dir():
            return
        cutoff = time.time() - SESSION_TTL_DAYS * 86400
        with self._lock():
            for p in self.paths.sessions.glob("*.json"):
                try:
                    old = p.stat().st_mtime < cutoff
                except OSError:
                    continue
                if old:
                    remove(p)

    # ---- defence in depth
    def sweep(self) -> int:
        """Defence in depth: purge every plugin-controlled copy that now matches a secret.

        Runs at session start, so a value that only became known later (a new .env entry) is
        removed from the store, its backup, session ledgers, the undo log and generated rule
        files. Returns the number of items purged from the store.
        """
        purged = 0
        with self._lock():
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
