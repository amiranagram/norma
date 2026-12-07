"""`norma why <k-id>`: one item explained from the saved store. Pure: it formats what the store holds and
nothing else, so a lookup re-checks no condition and states each recorded outcome as recorded, uncertainty kept."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from .items import find_item, orphaned, suspended
from .projector import until

LABEL = 14


def _row(label: str, text: str) -> str:
    return f"  {label + ':':<{LABEL}}{text}"


def _more(text: str) -> str:
    return " " * (LABEL + 2) + text


def _who(item: Dict[str, Any]) -> Optional[str]:
    source = item.get("source") or {}
    speaker = source.get("speaker")
    if not speaker:
        return None
    if speaker == "user":
        who = "the user"
    elif speaker.startswith("named:"):
        who = speaker[6:] + " (relayed by the user)"
    elif item.get("kind") == "advisory":
        who = "observed by Norma: repeated failures with no verified recovery"
    else:
        who = "observed by Norma"
        if item.get("confirmed"):
            who += f", confirmed by the user on {item['confirmed']}"
    how = (item.get("evidence") or {}).get("how")
    parts = [who] + [p for p in (source.get("date"), how) if p]
    commit = (item.get("evidence") or {}).get("commit")
    return ", ".join(parts) + (f" (at commit {commit})" if commit else "")


def _scope(item: Dict[str, Any]) -> List[str]:
    scope = item.get("scope") or {}
    out = []
    if scope.get("paths"):
        out.append("files matching " + ", ".join(scope["paths"]))
    tasks = scope.get("tasks") or {}
    if tasks.get("triggers"):
        text = "tasks that mention " + ", ".join(tasks["triggers"])
        if tasks.get("exclude"):
            text += " (not " + ", ".join(tasks["exclude"]) + ")"
        out.append(text)
    if scope.get("commands"):
        out.append("commands matching " + ", ".join(scope["commands"]))
    if not out and item.get("kind") == "advisory":
        area = (item.get("evidence") or {}).get("area") or []
        out.append("before " + (item["evidence"].get("procedure") or "the procedure") + " is run again"
                   + (" in " + ", ".join(area) if area else ""))
    return out or ["the whole project"]


def _guard(item: Dict[str, Any]) -> List[str]:
    guard = item.get("guard")
    if not guard:
        return []
    watched = [*(guard.get("paths") or []), *(guard.get("commands") or [])]
    if item.get("enforcement") == "block":
        escalated = any("escalated" in (r.get("change") or "") for r in item.get("revisions") or [])
        how = "blocks actions that break it" + (" (since its second distinct breach)" if escalated else "")
    else:
        how = "reminds Claude on the first breach and blocks the next one"
    out = [f"{how}: {', '.join(watched)}"]
    if guard.get("alternative"):
        out.append("instead: " + guard["alternative"])
    if item.get("staged_check"):
        out.append("staged commits are checked against it (norma check --staged)")
    return out


def _branch_note(c: Dict[str, Any]) -> Optional[str]:
    """What the last lifecycle check recorded about a branch it could not settle."""
    branch, into = c.get("branch"), c.get("into") or "its target branch"
    if c.get("unverifiable"):
        return f"at the last check Norma could not tell whether {branch} was merged (no git or no target branch)"
    if c.get("deleted_unmerged"):
        if c.get("seen_unmerged"):
            return f"at the last check {branch} had been deleted without its work being merged into {into}"
        return (f"at the last check {branch} had been deleted; Norma can’t verify whether it was merged into {into}, "
                "so the rule still applies")
    return None


def _status(item: Dict[str, Any], items: List[Dict[str, Any]]) -> List[str]:
    status = item.get("status")
    reason = item.get("status_reason")
    if status == "needs-review":
        return ["needs review" + (f": {reason}" if reason else ""),
                f"not delivered or enforced until the user confirms it (norma confirm {item['id']}) or retires it"]
    if status == "retired":
        when = next((r.get("date") for r in reversed(item.get("revisions") or [])
                     if (r.get("change") or "").startswith("retired")), None)
        return ["retired" + (f" on {when}" if when else "")]
    if status == "active" and suspended(item, items):
        return [f"active, but waiting: the rule it narrows, {item['narrows']}, needs review"]
    if status == "active" and orphaned(item, items):
        return [f"no longer in force: the rule it narrows, {item['narrows']}, is no longer in force"]
    return [str(status)]


def _ended(item: Dict[str, Any]) -> Optional[str]:
    """Why a retired item ended, as recorded."""
    reason = item.get("status_reason")
    if item.get("status") != "retired" or not reason:
        return None
    if reason == "superseded":
        return "replaced by a newer rule"
    if reason == "undone":
        return "its recording was undone"
    if reason.startswith("ended: "):
        reason = reason[len("ended: "):]
        if reason == "the user said it no longer applies" and item.get("conditions"):
            return reason + " (Norma did not observe the end condition itself)"
    return reason


def _line(other: Dict[str, Any], items: List[Dict[str, Any]], extra: str = "") -> str:
    state = other.get("status")
    if state == "active" and (orphaned(other, items) or suspended(other, items)):
        state = "active, not in force"
    return f"{other['id']} [{state}] {other.get('statement', '')}{extra}"


def _scoped(other: Dict[str, Any]) -> str:
    paths = (other.get("scope") or {}).get("paths")
    return f" (in {', '.join(paths)})" if paths else ""


def explain(item: Dict[str, Any], items: List[Dict[str, Any]]) -> str:
    out = [f"{item['id']}  {item.get('kind', 'item')}, {item.get('status', 'unknown status')}",
           f"  {item.get('statement', '')}", ""]
    if item.get("rationale"):
        out.append(_row("Why", item["rationale"]))
    who = _who(item)
    if who:
        out.append(_row("From", who))
    evidence = item.get("evidence") or {}
    if evidence.get("failed") and evidence.get("worked"):
        out.append(_row("Learned", f"{evidence['failed']} failed, then {evidence['worked']} worked"))
    if item.get("kind") == "advisory" and evidence.get("failures"):
        out.append(_row("Seen", f"{evidence['failures']} failure(s) in {evidence.get('sessions', 1)} session(s), "
                                f"{evidence.get('first', '?')} to {evidence.get('last', '?')}"))
    scope = _scope(item)
    out.append(_row("Applies to", scope[0]))
    out += [_more(s) for s in scope[1:]]
    parent_id = item.get("narrows")
    if parent_id:
        parent = find_item(items, parent_id) if str(parent_id).startswith("k-") else None
        if parent:
            out.append(_row("Exception to", _line(parent, items)))
        elif item.get("narrows_text"):
            out.append(_row("Exception to", f"\"{item['narrows_text']}\" ({item.get('narrows_file', 'CLAUDE.md')})"))
        else:
            out.append(_row("Exception to", str(parent_id)))
    guard = _guard(item)
    if guard:
        live = item.get("status") == "active" and not orphaned(item, items) and not suspended(item, items)
        out.append(_row("Guard", guard[0] if live else "not enforced now; while in force it " + guard[0]))
        out += [_more(g) for g in guard[1:]]
    conditions = item.get("conditions") or []
    if conditions:
        label = "Would end" if item.get("status") != "retired" else "Was to end"
        out.append(_row(label, "when " + " or ".join(until(c) for c in conditions)))
        for c in conditions:
            note = _branch_note(c) if c.get("type") == "branch_merged" and item.get("status") != "retired" else None
            if note:
                out.append(_more(note))
        if item.get("status") != "retired" and any(c.get("type") != "stated" for c in conditions):
            out.append(_more("Norma checks this when a Claude session starts; `norma why` only reads the result"))
    status = _status(item, items)
    out.append(_row("Status", status[0]))
    out += [_more(s) for s in status[1:]]
    ended = _ended(item)
    if ended:
        out.append(_row("Ended by", ended))
    if item.get("superseded_by"):
        new = find_item(items, item["superseded_by"])
        out.append(_row("Replaced by", _line(new, items) if new else item["superseded_by"]))
    replaced = []
    for ref in item.get("supersedes") or []:
        old = find_item(items, ref)
        replaced.append(_line(old, items) if old else
                        f"a CLAUDE.md line in {ref[3:].rsplit('#', 1)[0]}" if ref.startswith("md:") else ref)
    if replaced:
        out.append(_row("Replaced", replaced[0]))
        out += [_more(r) for r in replaced[1:]]
    children = [c for c in items if c.get("narrows") == item["id"]]
    if item.get("status") != "retired":  # a live rule's retired exceptions are history, not part of it
        children = [c for c in children if c.get("status") != "retired"]
    if children:
        out.append(_row("Exceptions", _line(children[0], items, _scoped(children[0]))))
        out += [_more(_line(c, items, _scoped(c))) for c in children[1:]]
    watch = [w["path"] for w in item.get("watch") or [] if w.get("path")]
    if watch:
        out.append(_row("Follows", ", ".join(watch) + " (if moved)"))
    history = item.get("revisions") or []
    if len(history) > 1:
        out.append(_row("History", f"rev {history[0].get('rev')} {history[0].get('date', '')}: {history[0].get('change', '')}"))
        out += [_more(f"rev {r.get('rev')} {r.get('date', '')}: {r.get('change', '')}") for r in history[1:]]
    return "\n".join(out)


def unknown(item_id: str, items: List[Dict[str, Any]], store: str, exists: bool) -> str:
    if not exists:
        return f"norma: no rule {item_id}: there is no {store} (is this the right project?)"
    if not items:
        return f"norma: no rule {item_id}: {store} holds no rules"
    near = [i["id"] for i in items if i["id"].startswith(item_id[:5])][:3]
    hint = f" Similar ids: {', '.join(near)}." if near else ""
    return f"norma: no rule {item_id} in {store}.{hint} Run `norma status` to list the rules."
