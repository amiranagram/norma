"""`norma` command line: used by Claude (via Bash) and by the hooks launcher."""
from __future__ import annotations

import json
import sys
from typing import List

from .items import ITEM_ID

USAGE = """usage: norma <command>
  record            read one JSON record on stdin and keep it (see the protocol in the session context)
  dismiss <cN>...   mark cue(s) as not durable
  status            list what Norma knows
  why <k-id>        explain one rule: what it says, who set it and why, where it applies, its status,
                    what would end it or what did, its exceptions and replacement (read-only; works without
                    Claude): exit 0 found, 1 no such rule, 2 the store could not be read
  forget <k-id>     retire an item at the user's request
  undo [k-id]       revert this session's last Norma change (or the latest one about k-id)
  end <k-id>        end a temporary rule because its condition is met
  confirm <k-id>    keep a rule that needs review, as written (or confirm an observed lesson)
  enforce <k-id>    block actions that break a guarded rule from now on (only when the user asks)
  enable-check <k-id> [--no-exception]  also check staged commits against a file restriction (only when the user asks)
  disable-check <k-id>  stop checking staged commits against it
  check --staged    check the staged commit against the enabled rules (read-only; works without Claude):
                    exit 0 nothing breaks them, 1 a violation, 2 the check could not run
  reconcile [--force]  regenerate .claude/rules/norma/ from the store
  repair            restore .norma/knowledge.json from the last good copy
  hook <event>      (used by Claude Code hooks)"""


def main(argv: List[str]) -> int:
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(USAGE)
        return 0
    cmd, args = argv[0], argv[1:]
    if cmd == "hook":
        from .hooks import main as hook_main
        return hook_main(args[0] if args else "")
    if cmd == "check":  # read-only: dispatched before anything that could write is built
        if args != ["--staged"]:
            print("usage: norma check --staged", file=sys.stderr)
            return 2
        import os
        from .staged import evaluate
        code, lines = evaluate(os.getcwd())
        print("\n".join(lines), file=sys.stderr if code == 2 else sys.stdout)
        return code
    if cmd == "why":  # read-only: the saved store as it is, no reconcile, no lifecycle check, no file created
        return why(args)
    from .service import Norma, find_root
    app = Norma(find_root())
    if cmd == "record":
        result = app.record(sys.stdin.read())
        print(json.dumps(result, ensure_ascii=False, indent=1))
        return 0 if result["result"] in ("recorded", "duplicate", "needs_decision") else 1
    if cmd == "dismiss":
        ids = [a for arg in args for a in arg.split(",") if a]
        print(json.dumps(app.dismiss(ids)))
        return 0
    if cmd == "status":
        print(app.status())
        return 0
    if cmd == "forget" and args:
        result = app.forget(args[0])
        print(json.dumps(result))
        return 0 if result["result"] == "retired" else 1
    if cmd == "enable-check" and len(args) == 2 and args[1] == "--no-exception" and ITEM_ID.match(args[0]):
        result = app.enable_check(args[0], no_exception=True)
        print(json.dumps(result))
        return 0 if result["result"] in ("enabled", "unchanged") else 1
    if cmd in ("end", "confirm", "enforce", "enable-check", "disable-check"):
        if len(args) != 1 or not ITEM_ID.match(args[0]):
            print(json.dumps({"result": "rejected", "reason": f"usage: norma {cmd} <k-id>"}))
            return 2
        result = {"end": app.end, "confirm": app.confirm, "enforce": app.enforce, "enable-check": app.enable_check,
                  "disable-check": app.disable_check}[cmd](args[0])
        print(json.dumps(result))
        return 0 if result["result"] not in ("rejected", "pending") else 1
    if cmd == "undo":
        result = app.undo(args[0] if args else None)
        print(json.dumps(result))
        return 0 if result["result"] == "undone" else 1
    if cmd == "reconcile":
        print(json.dumps(app.reconcile(force="--force" in args)))
        return 0
    if cmd == "repair":
        print(app.repair())
        return 0
    print(USAGE, file=sys.stderr)
    return 2


def why(args: List[str]) -> int:
    if len(args) != 1 or not ITEM_ID.match(args[0]):
        print("usage: norma why <k-id>  (an id like k-3f9a1c, from a reminder, a denial or `norma status`)", file=sys.stderr)
        return 2
    from .explain import explain, unknown
    from .items import find_item
    from .service import find_root
    from .store import Paths, StoreCorrupt, load_knowledge
    paths = Paths(find_root())
    try:
        items = load_knowledge(paths)["items"]
    except (StoreCorrupt, OSError) as e:
        print(f"norma: cannot read the store: {e}", file=sys.stderr)
        return 2
    item = find_item(items, args[0])
    if item is None:
        print(unknown(args[0], items, f"{paths.root}/.norma/knowledge.json", paths.knowledge.exists()), file=sys.stderr)
        return 1
    print(explain(item, items))
    return 0
