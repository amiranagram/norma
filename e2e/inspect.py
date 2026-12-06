"""Per session of a drive.py run: Precedent context delivered (rule-file loads and hook context), each
Bash/Edit call, and route responses of services/api/app.py. Usage: inspect.py <project> <drive output>"""
import json, re, subprocess, sys
from pathlib import Path

project, out = Path(sys.argv[1]), Path(sys.argv[2]).read_text()
sessions = dict(re.findall(r"^SESSION ([A-Z]) (\S+)", out, re.M))
base = Path.home() / ".claude/projects" / re.sub(r"[^A-Za-z0-9]", "-", str(project))
for name, sid in sorted(sessions.items()):
    print(f"  session {name}:")
    seen, corrections = set(), 0
    for line in (base / f"{sid}.jsonl").read_text().splitlines():
        d = json.loads(line)
        if d.get("uuid") in seen:
            continue
        seen.add(d.get("uuid"))
        if d.get("type") == "user" and isinstance(d["message"]["content"], str):
            print("    > " + d["message"]["content"][:110])
        a = d.get("attachment") or {}
        text = json.dumps(a)
        if a.get("type") == "hook_additional_context":
            body = a["content"] if isinstance(a.get("content"), str) else " ".join(map(str, a.get("content") or []))
            corrections += body.count("no longer applies")
            if "Precedent (a project-knowledge plugin)" not in body:
                print("      [hook context]", body[:300].replace("\n", " "))
        elif "rules/precedent/" in text and a.get("type") != "hook_additional_context":
            for f in re.findall(r"rules/precedent/[\w.-]+\.md", text)[:1]:
                print("      [rule file loaded]", f)
        c = (d.get("message") or {}).get("content")
        if d.get("type") == "assistant" and isinstance(c, list):
            for x in c:
                if x.get("type") == "tool_use" and x["name"] in ("Bash", "Edit", "Write"):
                    i = x["input"]
                    print("      " + x["name"] + ": " + (i.get("command") or i.get("file_path") or "")[:120].replace("\n", "\\n"))
    print(f"    corrections delivered to Claude ('no longer applies' in hook context): {corrections}")
