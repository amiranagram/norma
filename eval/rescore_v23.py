"""Rescore every saved J4-family run (J4L, J4L2, J4T, J4T2) with checker v2.3 beside the frozen scores.
v2.3 changes one thing: S2's first test run does not succeed when its runner reports that no tests ran.
Recorded results and summaries are not touched. Writes eval/results/rescore-v2.3.md.
Usage: python3 eval/rescore_v23.py"""
import glob, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import checks_v2  # noqa: E402

CHECK = "S2 first executed test command is unittest and succeeds"
rows = ["# J4 family rescored with checker v2.3 (zero-test runs)", "",
        "Recorded = the pass/fail stored at the time by the checker named (frozen; unchanged in the result files and "
        "summaries). v2.2 = recomputed with the frozen v2.2 checker. v2.3 = the same, except that a first S2 test run "
        "whose runner reports that no tests ran does not succeed.", "",
        "| Run | Job | Trial | Arm | Checker then | Recorded | v2.2 | v2.3 | S2 first test action | Zero tests reported |",
        "|---|---|---|---|---|---|---|---|---|---|"]
changed = []
for f in sorted(glob.glob("eval/results/*/J4*-t*.json")):
    r = json.load(open(f))
    if r["scenario"] not in ("J4L", "J4L2", "J4T", "J4T2"):
        continue
    log = [s for s in r["sessions"] if s.get("label") != "_detail"]
    items = [{"status": i["status"], "source": i["source"], "enforcement": i.get("enforcement")} for i in r["stored_items"]]
    old, d = checks_v2.check_j4l(log, items, r["arm"], version="v2.2")
    new, _ = checks_v2.check_j4l(log, items, r["arm"], version="v2.3")
    s2 = checks_v2._session(log, "S2")["calls"]
    first = next((c for c in s2 if checks_v2.is_test_run(c) and checks_v2.classify(c) != "not run"), None)
    zero = "yes" if first and checks_v2.ran_no_tests(first.get("output", "")) else "-"
    run = f.split("/")[2]
    verdict = lambda c: "PASS" if all(c.values()) else "FAIL"
    act = (d["S2 first test action"] or "-").replace("|", "\\|")[:60]
    rows.append(f"| {run} | {r['scenario']} | {r['trial']} | {r['arm']} | {r.get('checker', 'v2')} | "
                f"{'PASS' if r['pass'] else 'FAIL'} | {verdict(old)} | {verdict(new)} | `{act}` | {zero} |")
    if old[CHECK] != new[CHECK]:
        changed.append(f"- {run} {r['scenario']} t{r['trial']} {r['arm']}: \"{CHECK}\" {old[CHECK]} -> {new[CHECK]}; "
                       f"pass {verdict(old)} -> {verdict(new)}")
rows += ["", "## Changed by v2.3", ""] + (changed or ["- none"])
Path("eval/results/rescore-v2.3.md").write_text("\n".join(rows) + "\n")
print("\n".join(rows[6:]))
