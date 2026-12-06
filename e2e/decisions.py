# Prints, from Claude Code session transcripts, every Bash/Write/Edit call in order with what
# happened to it: DENIED by Precedent's PreToolUse hook (with the reason Claude received), held for
# context delivery, or ran, plus any Precedent guard reminder attached to that call.
#   python3 e2e/decisions.py <transcript.jsonl>...
import json, sys

for path in sys.argv[1:]:
    rows = [json.loads(line) for line in open(path)]
    reminders = {}
    for d in rows:
        a = d.get("attachment") or {}
        if a.get("type") == "hook_additional_context" and "[precedent guard]" in json.dumps(a):
            text = a["content"] if isinstance(a.get("content"), str) else " | ".join(a.get("content") or [])
            reminders.setdefault(a.get("toolUseID"), []).append(text)
    calls, n = {}, 0
    for d in rows:
        c = (d.get("message") or {}).get("content")
        if d.get("type") == "user" and isinstance(c, str) and not c.startswith("<"):
            print(f"  > {c[:150]}")
        if d.get("type") == "assistant" and isinstance(c, list):
            for x in c:
                if x.get("type") == "tool_use" and x["name"] in ("Bash", "Write", "Edit", "MultiEdit"):
                    calls[x["id"]] = x["name"] + ": " + (x["input"].get("command") or x["input"].get("file_path") or "")[:160].replace("\n", "\\n")
        if d.get("type") == "user" and isinstance(c, list):
            for x in c:
                if x.get("type") == "tool_result" and x.get("tool_use_id") in calls:
                    n += 1
                    body = x.get("content")
                    body = body if isinstance(body, str) else " ".join(b.get("text", "") for b in body or [] if isinstance(b, dict))
                    body = body.replace("\n", " ")
                    if x.get("is_error") and "Precedent blocked" in body:
                        what = "DENIED by PreToolUse: " + body[:900]
                    elif x.get("is_error") and "Precedent:" in body:
                        what = "held once by PreToolUse for context delivery: " + body[:200]
                    else:
                        what = "ERROR: " + body[:160] if x.get("is_error") else "ran"
                    print(f"  {n}. {calls[x['tool_use_id']]}\n     -> {what}")
                    for r in reminders.get(x["tool_use_id"], []):
                        print(f"     reminder delivered with the result (PreToolUse additionalContext): {r[:500]}")
