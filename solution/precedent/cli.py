"""`precedent` command line: used by Claude (via Bash) and by the hooks launcher."""
from __future__ import annotations

import json
import sys
from typing import List

from .items import ITEM_ID

USAGE = """usage: precedent <command>
  record            read one JSON record on stdin and keep it (see the protocol in the session context)
  dismiss <cN>...   mark cue(s) as not durable
  status            list what Precedent knows
  forget <k-id>     retire an item at the user's request
  undo [k-id]       revert Precedent's last change (or the one about k-id)
  end <k-id>        end a temporary rule because its condition is met
  confirm <k-id>    keep a rule that needs review, as written (or confirm an observed lesson)
  enforce <k-id>    block actions that break a guarded rule from now on (only when the user asks)
  reconcile [--force]  regenerate .claude/rules/precedent/ from the store
  repair            restore .precedent/knowledge.json from the last good copy
  hook <event>      (used by Claude Code hooks)"""


def main(argv: List[str]) -> int:
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(USAGE)
        return 0
    cmd, args = argv[0], argv[1:]
    if cmd == "hook":
        from .hooks import main as hook_main
        return hook_main(args[0] if args else "")
    from .service import Precedent, find_root
    app = Precedent(find_root())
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
    if cmd in ("end", "confirm", "enforce"):
        if len(args) != 1 or not ITEM_ID.match(args[0]):
            print(json.dumps({"result": "rejected", "reason": f"usage: precedent {cmd} <k-id>"}))
            return 2
        result = {"end": app.end, "confirm": app.confirm, "enforce": app.enforce}[cmd](args[0])
        print(json.dumps(result))
        return 0 if result["result"] != "rejected" else 1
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
