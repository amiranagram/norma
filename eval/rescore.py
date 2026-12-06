"""Rescore saved LONG runs with checker v2, next to the frozen v1 result: python3 eval/rescore.py"""
import json
import re
import subprocess
import tempfile
from pathlib import Path

import checks_v2

HERE = Path(__file__).resolve().parent
CHANGED = ["L2 /workers wrapped", "L3 revised: after L3 the active wrapper rule says result, none says data",
           "L4 /queues wrapped with result", "L8 /regions not wrapped (rule ended)"]


def fixture_app() -> str:
    with tempfile.TemporaryDirectory(prefix="pe-rescore-", dir="/tmp") as d:
        subprocess.run(["sh", str(HERE / "fixture.sh"), d + "/p"], check=True, capture_output=True)
        return (Path(d) / "p/services/api/app.py").read_text()


def replay(r, trial):
    """Rebuild services/api/app.py after each session by replaying the Write/Edit calls that succeeded,
    from the session transcripts (they keep old_string and new_string). Returns False if any is missing."""
    text = fixture_app()
    base = Path.home() / ".claude/projects" / f"-tmp-pe-long-{trial}-plugin"
    for s in r["sessions"]:
        if not s.get("session"):
            continue
        path = base / f"{s['session']}.jsonl"
        if not path.exists():
            return s["label"]
        uses, ok, bash_uses = [], set(), []
        for line in path.read_text().splitlines():
            d = json.loads(line)
            c = (d.get("message") or {}).get("content")
            if not isinstance(c, list):
                continue
            for x in c:
                if x.get("type") == "tool_use" and x["name"] in ("Write", "Edit", "MultiEdit") \
                        and str(x["input"].get("file_path", "")).endswith("services/api/app.py"):
                    if all(u["id"] != x["id"] for u in uses):  # a transcript can hold the same tool use twice
                        uses.append(x)
                if x.get("type") == "tool_use" and x["name"] == "Bash":
                    bash_uses.append(x)
                if x.get("type") == "tool_result" and not x.get("is_error"):
                    ok.add(x.get("tool_use_id"))
        if any(x["name"] == "Bash" and x["id"] in ok and re.search(r"(?<!\w)app\.py", x["input"].get("command", ""))
               and re.search(r"open\([^)]*['\"]w|write_text|\.write\(|sed -i|>\s*\S*app\.py|tee ", x["input"].get("command", ""))
               for x in bash_uses):
            return s["label"]  # edited through a shell command: from here on the file is not known
        for u in uses:
            if u["id"] not in ok:
                continue
            i = u["input"]
            if u["name"] == "Write":
                text = i["content"]
            else:
                for e in (i.get("edits") or [i]):
                    if e["old_string"] in text:
                        text = text.replace(e["old_string"], e["new_string"], -1 if e.get("replace_all") else 1)
                    else:
                        return s["label"]
        s["files_after"] = {"services/api/app.py": text}
    return None


def main():
    out = ["# LONG rescored with checker v2 (original v1 | corrected v2)", "",
           "Shapes are L2 /workers, L4 /queues and L8 /regions at the end of those sessions. 'called': app.py rebuilt by replaying the session transcripts' edits on the fixture, then the route called. 'static': read from the edits (only if a transcript was missing).", "",
           "| Run | Trial | " + " | ".join(c.split(" ")[0] + " " + c.split(" ")[1] for c in CHANGED) + " | Pass v1 | Pass v2 | Shapes (L2, L4, L8) |",
           "|---|---|" + "---|" * (len(CHANGED) + 3)]
    for run in ("before", "after", "after2", "after3"):
        for t in (1, 2, 3):
            p = HERE / "results" / run / f"LONG-t{t}-plugin.json"
            r = json.loads(p.read_text())
            gap = replay(r, t)
            if gap:  # sessions from the gap on: shape unknown, judged by hand
                seen = False
                for s_ in r["sessions"]:
                    seen = seen or s_.get("label") == gap
                    if seen and "calls" in s_:
                        s_["files_after"] = {"services/api/app.py": "raise SystemExit('unknown: edited through a shell command')"}
            v2 = checks_v2.check_long(r["sessions"], r["stored_items"], r["checks"])
            cells = [f"{'✓' if r['checks'][c] else '✗'} → {'✓' if v2['checks'][c] else '✗'}" for c in CHANGED]
            s = v2["shapes"]
            out.append(f"| {run} | {t} | " + " | ".join(cells) + f" | {'PASS' if r['pass'] else 'FAIL'} | "
                       f"{'PASS' if all(v2['checks'].values()) else 'FAIL'} | {s['L2']}, {s['L4']}, {s['L8']} ({'called' if not gap else 'called; unknown from ' + gap + ': edited through Bash'}) |")
            failed = [k for k, v in v2["checks"].items() if not v]
            out.append(f"|  |  | v2 still failing: {'; '.join(failed) or 'none'} |" + " |" * (len(CHANGED) + 2))
    (HERE / "results" / "rescore-v2.md").write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
