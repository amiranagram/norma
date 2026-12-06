"""Domain core: Items, record validation and the consolidation decision. Pure: no I/O.

Vocabulary: docs/glossary.md. Every input here is untrusted (it comes from the model, which may
have read it from repository files or tool output), so validation is strict and total.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Dict, List, Optional, Tuple

KINDS = ("decision", "convention", "procedure", "constraint")
CONDITION_TYPES = ("until_date", "branch_merged", "path_exists", "path_absent", "stated")
RECORD_FIELDS = {"kind", "statement", "rationale", "speaker", "scope", "conditions", "targets", "guard", "cue", "resolution"}
SCOPE_FIELDS = {"paths", "tasks", "commands"}
TASK_FIELDS = {"triggers", "exclude"}
RESOLUTION_FIELDS = {"supersedes", "narrows", "new"}
SPEAKER = re.compile(r"^(user|observed|named:[A-Za-z][A-Za-z .'-]{0,39})$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ITEM_ID = re.compile(r"^k-[0-9a-f]{6,12}$")
MD_REF = re.compile(r"^md:[A-Za-z0-9_./ -]{1,200}#[0-9a-f]{8}$")
REF = re.compile(ITEM_ID.pattern[:-1] + "|" + MD_REF.pattern[1:])
CUE_ID = re.compile(r"^c[0-9]{1,4}$")
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
MARKUP = re.compile(r"<!--|-->|^\s*#|^\s*---")
GLOB = re.compile(r"^[A-Za-z0-9_.*?/{},\[\]@+-]+$")

STOPWORDS = set(
    "a an the and or but to of in on for with without by from at as is are be been was were it its this that these those "
    "we our you your they them i me my use using used always never not no do does dont don't should must shall will can "
    "all any each every when where which who whom whose than then so such only also just please here there into onto "
    "instead rather new old".split()
)

DUPLICATE_SIMILARITY = 0.8
CANDIDATE_SIMILARITY = 0.3
SAME_SCOPE_SIMILARITY = 0.08  # within an overlapping scope, little shared wording already warrants a look


class Invalid(ValueError):
    """A record was rejected; `field` names the offending field."""

    def __init__(self, field: str, message: str):
        super().__init__(f"{field}: {message}")
        self.field = field
        self.message = message


def _text(value: Any, field: str, min_len: int, max_len: int) -> str:
    if not isinstance(value, str):
        raise Invalid(field, "must be a string")
    v = " ".join(value.split())
    if "\n" in value or "\r" in value:
        raise Invalid(field, "must be a single line")
    if CONTROL.search(value):
        raise Invalid(field, "contains control characters")
    if MARKUP.search(v):
        raise Invalid(field, "must not contain markdown headings, '---' or HTML comments")
    if not (min_len <= len(v) <= max_len):
        raise Invalid(field, f"must be {min_len}-{max_len} characters")
    return v


def _str_list(value: Any, field: str, max_items: int, max_len: int, pattern: Optional[re.Pattern] = None) -> List[str]:
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > max_items:
        raise Invalid(field, f"must be a list of at most {max_items} strings")
    out = []
    for i, v in enumerate(value):
        s = _text(v, f"{field}[{i}]", 1, max_len)
        if pattern is not None and not pattern.match(s):
            raise Invalid(f"{field}[{i}]", "has characters that are not allowed")
        if s not in out:
            out.append(s)
    return out


def _path_glob(s: str, field: str) -> str:
    if s.startswith("/") or s.startswith("~") or ".." in s.split("/"):
        raise Invalid(field, "must be a path relative to the project root")
    return s[2:] if s.startswith("./") else s


def validate_scope(raw: Any) -> Dict[str, Any]:
    if raw is None:
        raw = {}
    if not isinstance(raw, dict) or set(raw) - SCOPE_FIELDS:
        raise Invalid("scope", "must be an object with only paths, tasks, commands")
    paths = [_path_glob(p, "scope.paths") for p in _str_list(raw.get("paths"), "scope.paths", 10, 120, GLOB)]
    tasks_raw = raw.get("tasks") or {}
    if not isinstance(tasks_raw, dict) or set(tasks_raw) - TASK_FIELDS:
        raise Invalid("scope.tasks", "must be an object with only triggers, exclude")
    triggers = [t.lower() for t in _str_list(tasks_raw.get("triggers"), "scope.tasks.triggers", 12, 40)]
    exclude = [t.lower() for t in _str_list(tasks_raw.get("exclude"), "scope.tasks.exclude", 12, 40)]
    if exclude and not triggers:
        raise Invalid("scope.tasks", "exclude needs triggers")
    commands = _str_list(raw.get("commands"), "scope.commands", 10, 80)
    scope: Dict[str, Any] = {}
    if paths:
        scope["paths"] = paths
    if triggers:
        scope["tasks"] = {"triggers": triggers, "exclude": exclude}
    if commands:
        scope["commands"] = commands
    return scope


BRANCH = re.compile(r"^(?!-)(?!.*\.\.)[A-Za-z0-9._/@+-]{1,100}$")


def _branch(value: Any, field: str) -> str:
    name = _text(value, field, 1, 100)
    if not BRANCH.match(name):
        raise Invalid(field, "must be a plain git branch name")
    return name


def validate_conditions(raw: Any) -> List[Dict[str, str]]:
    if raw is None:
        return []
    if not isinstance(raw, list) or len(raw) > 3:
        raise Invalid("conditions", "must be a list of at most 3 conditions")
    out = []
    for i, c in enumerate(raw):
        f = f"conditions[{i}]"
        if not isinstance(c, dict) or c.get("type") not in CONDITION_TYPES:
            raise Invalid(f, "type must be one of " + ", ".join(CONDITION_TYPES))
        t = c["type"]
        allowed = {"until_date": {"type", "date"}, "branch_merged": {"type", "branch", "into"},
                   "path_exists": {"type", "path"}, "path_absent": {"type", "path"}, "stated": {"type", "description"}}[t]
        if set(c) - allowed:
            raise Invalid(f, "unexpected fields for " + t)
        if t == "until_date":
            d = _text(c.get("date"), f + ".date", 10, 10)
            if not DATE.match(d):
                raise Invalid(f + ".date", "must be YYYY-MM-DD")
            out.append({"type": t, "date": d})
        elif t == "branch_merged":
            cond = {"type": t, "branch": _branch(c.get("branch"), f + ".branch")}
            if c.get("into"):
                cond["into"] = _branch(c.get("into"), f + ".into")
            out.append(cond)
        elif t in ("path_exists", "path_absent"):
            out.append({"type": t, "path": _path_glob(_text(c.get("path"), f + ".path", 1, 120), f + ".path")})
        else:
            out.append({"type": t, "description": _text(c.get("description"), f + ".description", 3, 120)})
    return out


def validate_guard(raw: Any) -> Optional[Dict[str, Any]]:
    if raw is None:
        return None
    if not isinstance(raw, dict) or set(raw) - {"paths", "commands", "alternative", "block"}:
        raise Invalid("guard", "must be an object with only paths, commands, alternative, block")
    if not isinstance(raw.get("block", False), bool):
        raise Invalid("guard.block", "must be true or false")
    paths = [_path_glob(p, "guard.paths") for p in _str_list(raw.get("paths"), "guard.paths", 10, 120, GLOB)]
    commands = _str_list(raw.get("commands"), "guard.commands", 10, 80)
    if not paths and not commands:
        raise Invalid("guard", "needs paths or commands")
    guard: Dict[str, Any] = {"paths": paths, "commands": commands}
    if raw.get("alternative"):
        guard["alternative"] = _text(raw["alternative"], "guard.alternative", 3, 200)
    if raw.get("block"):
        guard["block"] = True
    return guard


def _checked_guard(raw: Any, speaker: str) -> Dict[str, Any]:
    guard = validate_guard(raw)
    if guard and guard.get("block") and speaker == "observed":
        raise Invalid("guard.block", "only a rule the user stated can block at once; an observed lesson stays advisory")
    return {"guard": guard}


def validate_record(raw: Any) -> Dict[str, Any]:
    """Normalise a record request or raise Invalid. Never trusts the caller."""
    if not isinstance(raw, dict):
        raise Invalid("record", "must be a JSON object")
    extra = set(raw) - RECORD_FIELDS
    if extra:
        raise Invalid(sorted(extra)[0], "is not a known field")
    kind = raw.get("kind")
    if kind not in KINDS:
        raise Invalid("kind", "must be one of " + ", ".join(KINDS))
    statement = _text(raw.get("statement"), "statement", 8, 200)
    rationale = raw.get("rationale")
    if rationale is not None:
        rationale = _text(rationale, "rationale", 3, 300)
    speaker = raw.get("speaker", "user")
    if not isinstance(speaker, str) or not SPEAKER.match(speaker):
        raise Invalid("speaker", "must be 'user', 'observed' or 'named:<Name>'")
    cue = raw.get("cue")
    if cue is not None and (not isinstance(cue, str) or not CUE_ID.match(cue)):
        raise Invalid("cue", "must look like c1")
    resolution = raw.get("resolution") or {}
    if not isinstance(resolution, dict) or set(resolution) - RESOLUTION_FIELDS:
        raise Invalid("resolution", "must be an object with only supersedes, narrows, new")
    supersedes_raw = resolution.get("supersedes")
    if isinstance(supersedes_raw, str):
        supersedes_raw = [supersedes_raw]  # a single id is accepted as a one-element list
    supersedes = _str_list(supersedes_raw, "resolution.supersedes", 5, 220, REF)
    if sum(1 for r in supersedes if r.startswith("md:")) > 1:
        raise Invalid("resolution.supersedes", "can replace at most one CLAUDE.md line at a time")
    narrows = resolution.get("narrows")
    if narrows is not None and (not isinstance(narrows, str) or not REF.match(narrows)):
        raise Invalid("resolution.narrows", "must be an item id or a md: line id")
    new = resolution.get("new", False)
    if not isinstance(new, bool):
        raise Invalid("resolution.new", "must be true or false")
    return {
        "kind": kind,
        "statement": statement,
        "rationale": rationale,
        "speaker": speaker,
        "scope": validate_scope(raw.get("scope")),
        **_checked_guard(raw.get("guard"), speaker),
        "conditions": validate_conditions(raw.get("conditions")),
        "targets": [_path_glob(t, "targets") if "/" in t else t for t in _str_list(raw.get("targets"), "targets", 10, 120)],
        "cue": cue,
        "resolution": {"supersedes": supersedes, "narrows": narrows, "new": new},
    }


def _stem(word: str) -> str:
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def tokens(text: str) -> set:
    words = re.findall(r"[a-z0-9][a-z0-9._:/@+-]*", text.lower())
    return {_stem(w.strip(".:/")) for w in words if w not in STOPWORDS and len(w) > 1}


def similarity(a: str, b: str) -> float:
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def scope_key(scope: Dict[str, Any]) -> Tuple:
    return (tuple(sorted(scope.get("paths", []))), tuple(sorted(scope.get("tasks", {}).get("triggers", []))),
            tuple(sorted(scope.get("commands", []))))


def _static_prefix(glob: str) -> str:
    return re.split(r"[*?{\[]", glob.lstrip("/"), maxsplit=1)[0]


def scopes_overlap(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    pa, pb = a.get("paths", []), b.get("paths", [])
    # A project-wide rule covers every area, so it overlaps any path-scoped one (M6 evaluation: an unscoped
    # paraphrase of a services/api/** rule was added beside it instead of being offered as its revision).
    unscoped = lambda x: not (x.get("paths") or x.get("tasks") or x.get("commands"))
    if (unscoped(a) and pb) or (unscoped(b) and pa):
        return True
    if not pa and not pb:
        return scope_key(a) == scope_key(b) or not (a.get("tasks") or a.get("commands") or b.get("tasks") or b.get("commands"))
    if not pa or not pb:
        return False
    return any(x.startswith(y) or y.startswith(x) for x in map(_static_prefix, pa) for y in map(_static_prefix, pb))


def new_item_id(statement: str, now_iso: str, taken: set) -> str:
    seed = statement + now_iso
    for n in range(100):
        h = hashlib.sha1((seed + str(n)).encode()).hexdigest()[:6]
        if "k-" + h not in taken:
            return "k-" + h
    raise RuntimeError("could not allocate an item id")


def orphaned(item: Dict[str, Any], items: List[Dict[str, Any]]) -> bool:
    """An exception whose rule is no longer in force (forgotten, ended, superseded without re-pointing):
    it has nothing left to be an exception to. Stores written before exceptions were retired with their
    rule can hold one; it is treated as inactive everywhere until session start retires it."""
    parent_id = item.get("narrows")
    if not parent_id or not str(parent_id).startswith("k-"):
        return False
    parent = find_item(items, parent_id)
    return parent is not None and parent.get("status") not in ("active", "needs-review")


def suspended(item: Dict[str, Any], items: List[Dict[str, Any]]) -> bool:
    """An exception whose rule needs review: it waits with that rule (kept active, so it resumes when the rule is
    confirmed) and is not delivered, projected or enforced on its own meanwhile (M7 consistency pass)."""
    parent_id = item.get("narrows")
    if not parent_id or not str(parent_id).startswith("k-"):
        return False
    parent = find_item(items, parent_id)
    return parent is not None and parent.get("status") == "needs-review"


def in_force(item: Dict[str, Any], items: List[Dict[str, Any]]) -> bool:
    """The one test of whether an item applies now: active, and not an exception without its rule in force."""
    return item.get("status") == "active" and not orphaned(item, items) and not suspended(item, items)


def active(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [i for i in items if in_force(i, items)]


def find_item(items: List[Dict[str, Any]], item_id: str) -> Optional[Dict[str, Any]]:
    for i in items:
        if i["id"] == item_id:
            return i
    return None


def consolidation(record: Dict[str, Any], items: List[Dict[str, Any]],
                  lines: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Decide what a record means against current knowledge and human-written instruction lines.

    `lines` are CLAUDE.md lines as pseudo-items (id "md:<file>#<hash>"). Returns
    {"action": "duplicate", "item": id} | {"action": "needs_decision", "candidates": [...]}
    | {"action": "add"}; raises Invalid for impossible resolutions.
    """
    pool = list(items) + list(lines or [])
    res = record["resolution"]
    for sid in res["supersedes"]:
        target = find_item(pool, sid)
        if target is None or target["status"] != "active":
            raise Invalid("resolution.supersedes", f"{sid} is not an active item or a current CLAUDE.md line "
                          "(the file may have changed: re-run without resolution to see current candidates)")
    if res["narrows"]:
        parent = find_item(pool, res["narrows"])
        if parent is None or parent["status"] != "active":
            raise Invalid("resolution.narrows", f"{res['narrows']} is not an active item or a current CLAUDE.md line")
        if not record["scope"]:
            raise Invalid("scope", "an exception needs a narrower scope than its parent")
        if json.dumps(record["scope"], sort_keys=True) == json.dumps(parent.get("scope") or {}, sort_keys=True):
            raise Invalid("resolution.narrows", f"an exception needs a narrower scope than its parent, and {res['narrows']} has "
                          f"the same scope: if this replaces {res['narrows']}, use \"resolution\": {{\"supersedes\": [\"{res['narrows']}\"]}}")
    explicit = bool(res["supersedes"] or res["narrows"] or res["new"])
    scored = []
    for item in active(pool):
        if item["id"] in res["supersedes"] or item["id"] == res["narrows"] or item.get("kind") == "advisory":
            continue  # an advisory is evidence Norma keeps, never a rule a record is compared with
        sim = similarity(record["statement"], item["statement"])
        # A duplicate restates: it may drop words but adds none ("use bun ... not pnpm" vs "use pnpm"
        # shares most words, yet the new word makes it a possible contradiction, so it is offered instead).
        if (sim >= DUPLICATE_SIMILARITY and scope_key(item["scope"]) == scope_key(record["scope"])
                and tokens(record["statement"]) <= tokens(item["statement"])):
            return {"action": "duplicate", "item": item["id"]}
        if sim >= CANDIDATE_SIMILARITY or (sim >= SAME_SCOPE_SIMILARITY and scopes_overlap(item["scope"], record["scope"])):
            scored.append((sim, item))
    if scored and not explicit:
        scored.sort(key=lambda x: -x[0])
        cands = []
        for _, i in scored[:5]:
            c = {"id": i["id"], "statement": i["statement"], "scope": i["scope"]}
            if i["id"].startswith("md:"):
                c["where"] = f"{i['file']} line {i['lineno']} (written by a person)"
            cands.append(c)
        return {"action": "needs_decision", "candidates": cands}
    return {"action": "add"}


def build_item(record: Dict[str, Any], item_id: str, today: str, commit: Optional[str]) -> Dict[str, Any]:
    evidence: Dict[str, Any] = {"how": "stated in conversation" if record["speaker"] != "observed" else "observed"}
    if commit:
        evidence["commit"] = commit
    guard = {k: v for k, v in record["guard"].items() if k != "block"} if record["guard"] else None
    block = bool((record["guard"] or {}).get("block"))
    item = {
        "id": item_id,
        "kind": record["kind"],
        "statement": record["statement"],
        "rationale": record["rationale"],
        "source": {"speaker": record["speaker"], "date": today},
        "scope": record["scope"],
        "conditions": record["conditions"],
        "targets": record["targets"],
        "evidence": evidence,
        "guard": guard,
        "enforcement": ("block" if block else "remind") if guard else None,
        "status": "active",
        "rev": 1,
        "revisions": [{"rev": 1, "date": today, "change": "created" + (", blocking at the user's request" if block else "")}],
    }
    if record["resolution"]["supersedes"]:
        item["supersedes"] = list(record["resolution"]["supersedes"])
    if record["resolution"]["narrows"]:
        item["narrows"] = record["resolution"]["narrows"]
    return item


def retire(item: Dict[str, Any], reason: str, today: str, by: Optional[str] = None) -> None:
    item["status"] = "retired"
    item["status_reason"] = reason
    if by:
        item["superseded_by"] = by
    item["rev"] += 1
    item["revisions"].append({"rev": item["rev"], "date": today, "change": "retired: " + reason})


def restore(item: Dict[str, Any], today: str) -> None:
    item["status"] = "active"
    item.pop("status_reason", None)
    item.pop("superseded_by", None)
    item["rev"] += 1
    item["revisions"].append({"rev": item["rev"], "date": today, "change": "restored by undo"})


def apply_record(record: Dict[str, Any], items: List[Dict[str, Any]], today: str, now_iso: str,
                 commit: Optional[str], lines: Optional[List[Dict[str, Any]]] = None
                 ) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """Return (result, new_items). Does not mutate `items`.

    For an added item the result may carry "md_line" (a CLAUDE.md line it replaces) and
    "takeover" (an item whose CLAUDE.md line it takes over); the caller performs those edits.
    """
    import copy

    items = copy.deepcopy(items)
    lines = lines or []
    decision = consolidation(record, items, lines)
    if decision["action"] != "add":
        return decision, items
    item_id = new_item_id(record["statement"], now_iso, {i["id"] for i in items})
    item = build_item(record, item_id, today, commit)
    result: Dict[str, Any] = {"action": "added", "item": item_id, "superseded": []}
    for sid in record["resolution"]["supersedes"]:
        if sid.startswith("md:"):
            result["md_line"] = find_item(lines, sid)
        else:
            old = find_item(items, sid)
            retire(old, "superseded", today, by=item_id)
            # A revision that states no end keeps the old rule's end (M6.1 variation: the revised rule
            # outlived the merge that ended the original). The caller says so, so it can be corrected.
            if old.get("conditions") and not record["conditions"] and not item.get("conditions"):
                item["conditions"] = [dict(c) for c in old["conditions"]]
                result["kept_conditions"] = sid
            item["revisions"][-1]["change"] += f"; supersedes {sid}"
            # Its exceptions still hold: they now narrow the rule that replaced it.
            for child in items:
                if child.get("narrows") == sid and child.get("status") == "active":
                    child["narrows"] = item_id
                    child["rev"] += 1
                    child["revisions"].append({"rev": child["rev"], "date": today,
                                               "change": f"now narrows {item_id} (which superseded {sid})"})
            if old.get("projection"):
                result["takeover"] = old["id"]
                item["projection"] = dict(old["projection"])
        result["superseded"].append(sid)
    narrows = record["resolution"]["narrows"]
    if narrows and narrows.startswith("md:"):
        parent = find_item(lines, narrows)
        item["narrows_text"] = parent["statement"]
        item["narrows_file"] = parent["file"]
    if result.get("md_line"):
        item["projection"] = {"file": result["md_line"]["file"]}
    items.append(item)
    return result, items
