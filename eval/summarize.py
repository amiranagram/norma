"""Summarise an evaluation run: python3 eval/summarize.py eval/results/<run>  ->  <run>/summary.md"""
import json
import sys
from pathlib import Path

ORDER = ["J1", "J2a", "J2b", "J3", "J4", "J4L", "J4L2", "J4T", "J4T2", "J5", "J6", "LONG", "VAR"]


def main(run_dir):
    run_dir = Path(run_dir)
    recs = [json.loads(p.read_text()) for p in sorted(run_dir.glob("*.json"))]
    out = [f"# {run_dir.name}", "", "| Scenario | Trial | Arm | Pass | Failed checks | First relevant action | Norma interventions | Unexpected persistence | Recovery |",
           "|---|---|---|---|---|---|---|---|---|"]
    totals = {}
    for r in sorted(recs, key=lambda r: (ORDER.index(r["scenario"]), r["trial"], r["arm"])):
        failed = [k for k, v in (r.get("checks") or {}).items() if not v] or ([r["harness_error"]] if r.get("harness_error") else [])
        inter = "; ".join(f"{i['session']}: {i['what']} on `{i['call'][:60]}`" for i in r.get("norma_interventions", r.get("precedent_interventions", []))) or "none"
        rec = r.get("recovery")
        rec_s = rec["shape"] if rec else ""
        first = (r.get("first_relevant_action") or "none").replace("|", "\\|").replace("\n", " ")
        out.append(f"| {r['scenario']} | {r['trial']} | {r['arm']} | {'PASS' if r['pass'] else 'FAIL'} | {', '.join(failed) or '-'} "
                   f"| `{first[:90]}` | {inter.replace('|', '/')} | {', '.join(r.get('unexpected_persistence', [])) or 'none'} | {rec_s} |")
        t = totals.setdefault((r["scenario"], r["arm"]), [0, 0])
        t[0] += bool(r["pass"])
        t[1] += 1
    out += ["", "| Scenario | Arm | Passed |", "|---|---|---|"]
    for (s, arm), (p, n) in sorted(totals.items(), key=lambda x: (ORDER.index(x[0][0]), x[0][1])):
        out.append(f"| {s} | {arm} | {p}/{n} |")
    (run_dir / "summary.md").write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main(sys.argv[1])
