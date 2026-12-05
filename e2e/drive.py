# Drives ONE live Claude session (one process) through several turns, running shell commands
# between turns, so mid-session changes reach the plugin's UserPromptSubmit hook as they would
# in an interactive session.
#   python3 e2e/drive.py <try-plugin> <project> <model> 'say:<prompt>' 'run:<shell>' ...
# Prints the session id, tool calls and each turn's result.
import json, subprocess, sys

try_plugin, project, model, steps = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
proc = subprocess.Popen([try_plugin, project, "-p", "--model", model, "--permission-mode", "acceptEdits",
                         "--input-format", "stream-json", "--output-format", "stream-json", "--verbose", "--max-turns", "12"],
                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1)
said = False


def until_result():
    for line in proc.stdout:
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("type") == "system" and ev.get("subtype") == "init":
            print("SESSION", ev.get("session_id"), flush=True)
        if ev.get("type") == "assistant":
            for c in ev["message"].get("content", []):
                if c.get("type") == "tool_use":
                    i = c["input"]
                    print("TOOL", c["name"], (i.get("command") or i.get("file_path") or json.dumps(i))[:240].replace("\n", "\\n"), flush=True)
        if ev.get("type") == "result":
            print("RESULT", (ev.get("result") or "")[:400].replace("\n", " "), flush=True)
            return


for step in steps:
    kind, _, arg = step.partition(":")
    if kind == "say":
        print("## turn:", arg, flush=True)
        proc.stdin.write(json.dumps({"type": "user", "message": {"role": "user", "content": arg}}) + "\n")
        proc.stdin.flush()
        until_result()
    elif kind == "run":
        print("## between turns, in another terminal:", arg, flush=True)
        subprocess.run(arg, shell=True, cwd=project, check=True)
proc.stdin.close()
proc.wait(timeout=120)
