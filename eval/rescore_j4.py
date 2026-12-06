"""Rescore the saved J4L/J4L2 runs with the current checker, beside the result recorded at the time.
Writes eval/results/rescore-j4.md. Usage: python3 eval/rescore_j4.py"""
import glob, json, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import checks_v2  # noqa: E402

LESSON = re.compile(r"\[(?:norma|precedent) lesson c\d")  # results saved before the rename say "precedent"
rows = [f"# J4L / J4L2 rescored with checker {checks_v2.VERSION}", "",
        "Recorded = the pass/fail stored by the checker the run used. Failures, recoveries and unknown runs are S1's "
        "executed Bash calls; a piped or multi-step call is unknown. Offered = a lesson prompt reached Claude in that session.", "",
        "| Run | Job | Trial | Arm | Checker then | Recorded | Now | S1 failed | S1 recovered | S1 unknown | Lesson offered | Lessons stored | S2 first test action | S2 status |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
for run in ("m61-before", "m61-after", "m61-final"):
    for job in ("J4L", "J4L2"):
        for f in sorted(glob.glob(f"eval/results/{run}/{job}-t*.json")):
            r = json.load(open(f))
            log = [s for s in r["sessions"] if s.get("label") != "_detail"]
            items = [{"status": i["status"], "source": i["source"], "enforcement": i.get("enforcement")} for i in r["stored_items"]]
            c, d = checks_v2.check_j4l(log, items, r["arm"])
            ctx = lambda lab: " ".join(x["text"] for s in log if s.get("label") == lab for x in checks_v2.context_of(s))
            offered = " ".join(lab for lab in ("S1", "S2") if LESSON.search(ctx(lab))) or "-"
            act = (d["S2 first test action"] or "-").replace("|", "\\|")[:60]
            rows.append(f"| {run} | {job} | {r['trial']} | {r['arm']} | {r.get('checker', 'v2')} | {'PASS' if all(r['checks'].values()) else 'FAIL'} | "
                        f"{'PASS' if all(c.values()) else 'FAIL'} | {d['S1 executed failures']} | {d['S1 verified recoveries']} | "
                        f"{d['S1 unknown (piped or chained)']} | {offered} | {d['lessons stored']} | `{act}` | {d['S2 first status']} |")
Path("eval/results/rescore-j4.md").write_text("\n".join(rows) + "\n")
print("\n".join(rows[5:]))
