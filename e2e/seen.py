# What Norma told one Claude session, from that session's transcript (read-only):
#   python3 e2e/seen.py <project dir> <session id>
# Prints Norma's hook context and held-command reasons, and the advisory/lesson ids it mentions; or "nothing".
import glob, json, os, re, sys

project, sid = sys.argv[1], sys.argv[2]
config = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
munged = re.sub(r"[^A-Za-z0-9]", "-", os.path.realpath(project))
paths = glob.glob(os.path.join(config, "projects", munged, sid + ".jsonl"))
said = []
for path in paths:
    for line in open(path, errors="replace"):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        blob = json.dumps(d)
        for marker in ("Norma advisory", "[norma lesson", "Norma: project knowledge"):
            if marker not in blob:
                continue
            content = (d.get("message") or {}).get("content")
            texts = []
            if isinstance(content, list):
                for c in content:
                    if c.get("type") == "tool_result":
                        t = c.get("content")
                        texts.append(t if isinstance(t, str) else json.dumps(t))
            att = d.get("attachment") or {}
            texts += [json.dumps(att)] if att else []
            texts = texts or [blob]
            for t in texts:
                if marker in t:
                    i = t.index(marker)
                    said.append(t[i:i + 900].replace("\\n", " ").replace("\n", " "))
            break
if not paths:
    print(f"  Norma told it: (no transcript found for {sid})")
elif not said:
    print("  Norma told it: nothing")
for s in dict.fromkeys(said):
    print("  Norma told it: " + s)
