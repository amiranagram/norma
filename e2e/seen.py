# What Norma told one Claude session, from that session's transcript (read-only):
#   python3 e2e/seen.py <project dir> <session id>
# Prints each advisory, lesson note and knowledge delivery Norma sent (with real ids, not the protocol's
# placeholders), or "nothing".
import glob, json, os, re, sys

project, sid = sys.argv[1], sys.argv[2]
config = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
munged = re.sub(r"[^A-Za-z0-9]", "-", os.path.realpath(project))
paths = glob.glob(os.path.join(config, "projects", munged, sid + ".jsonl"))
MARK = re.compile(r"Norma advisory \(k-[0-9a-f]{4,}\)|\[norma lesson c\d+\]|Norma: project knowledge applies[^\"]{0,40}:")
said = []
for path in paths:
    for line in open(path, errors="replace"):
        text = line.replace("\\\\n", " ").replace("\\n", " ").replace('\\"', '"')
        for m in MARK.finditer(text):
            said.append(text[m.start():m.start() + 900].split('"}')[0].split('","')[0])
if not paths:
    print(f"  Norma told it: (no transcript found for {sid})")
elif not said:
    print("  Norma told it: nothing")
for s in dict.fromkeys(said):
    print("  Norma told it: " + s)
