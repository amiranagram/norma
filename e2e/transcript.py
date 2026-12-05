# Prints the tool calls (name + key input) and the final result from a claude stream-json transcript on stdin.
import json, sys
for line in sys.stdin:
    try: ev = json.loads(line)
    except ValueError: continue
    if ev.get("type") == "assistant":
        for c in ev["message"].get("content", []):
            if c.get("type") == "tool_use":
                i = c["input"]; print("TOOL", c["name"], (i.get("command") or i.get("file_path") or json.dumps(i))[:300].replace("\n", "\\n"))
    if ev.get("type") == "result":
        print("RESULT", (ev.get("result") or "")[:600].replace("\n", " "))
