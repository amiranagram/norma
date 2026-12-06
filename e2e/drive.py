# Drives live Claude sessions (one process each) through turns, running shell commands between
# turns, so changes made mid-session reach the plugin's hooks as they would in interactive use.
#   python3 e2e/drive.py <try-plugin> <project> <model> 'say:<prompt>' 'run:<shell>' 'B:say:<prompt>' ...
# A step may name its session ("A:", "B:", ...; default A); each session starts on its first turn.
# Prints, per turn, the session id, tool calls and result.
import json, os, re, subprocess, sys

try_plugin, project, model, steps = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
procs = {}


def start(name):
    procs[name] = subprocess.Popen([try_plugin, project, "-p", "--model", model, "--permission-mode", "acceptEdits",
                                    "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
                                    "--max-turns", os.environ.get("E2E_MAX_TURNS", "12")] + (["--allowedTools", *os.environ["E2E_ALLOWED_TOOLS"].split(), "--"]
                                                            if os.environ.get("E2E_ALLOWED_TOOLS") else []),
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1)


def until_result(name):
    for line in procs[name].stdout:
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("type") == "system" and ev.get("subtype") == "init":
            print(f"SESSION {name} {ev.get('session_id')}", flush=True)
        if ev.get("type") == "assistant":
            for c in ev["message"].get("content", []):
                if c.get("type") == "tool_use":
                    i = c["input"]
                    print(f"TOOL[{name}]", c["name"], (i.get("command") or i.get("file_path") or json.dumps(i))[:240].replace("\n", "\\n"), flush=True)
        if ev.get("type") == "result":
            print(f"RESULT[{name}]", (ev.get("result") or "")[:400].replace("\n", " "), flush=True)
            return


for step in steps:
    m = re.match(r"^([A-Z]):(say|run):(.*)$", step, re.S) or re.match(r"^()(say|run):(.*)$", step, re.S)
    name, kind, arg = (m.group(1) or "A"), m.group(2), m.group(3)
    if kind == "say":
        if name not in procs:
            start(name)
        print(f"## turn [{name}]:", arg, flush=True)
        procs[name].stdin.write(json.dumps({"type": "user", "message": {"role": "user", "content": arg}}) + "\n")
        procs[name].stdin.flush()
        until_result(name)
    else:
        print("## between turns, in another terminal:", arg, flush=True)
        subprocess.run(arg, shell=True, cwd=project, check=True)
for p in procs.values():
    p.stdin.close()
for p in procs.values():
    p.wait(timeout=120)
