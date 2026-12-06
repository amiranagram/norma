"""Repro: an update interrupted after the store is saved but before CLAUDE.md is edited leaves the delivered
instructions inconsistent with the store. Before the M7 consistency pass nothing repaired it; now the next
session start finishes it. Run: python3 -I e2e/md-interrupt-repro.py"""
import json, os, sys
H = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "solution")
sys.path.insert(0, H); sys.path.insert(0, os.path.join(H, "tests"))
from test_claude_md import setup, rec, pnpm_ref
from norma import service, hooks

class Killed(Exception): pass
real = service.persist
def dies_on_claude_md(path, text, guard, check=None):
    if path.name == "CLAUDE.md":
        raise Killed()
    return real(path, text, guard, check)

def show(a, label):
    md = (a.root / "CLAUDE.md").read_text()
    st = [(i["id"], i["status"], i["statement"][:40]) for i in json.loads(a.paths.knowledge.read_text())["items"]]
    rules = "".join(p.read_text() for p in a.paths.rules.glob("*.md")) if a.paths.rules.is_dir() else ""
    print(f"  {label}: store={st}\n     CLAUDE.md has pnpm line: {'pnpm' in md}; bun line: {'bun' in md.lower()}; rule files have bun: {'bun' in rules.lower()}")

# A. record that replaces a CLAUDE.md line, killed between store save and CLAUDE.md edit
a = setup()
service.persist = dies_on_claude_md
try:
    rec(a, statement="Use bun for all package scripts", resolution={"supersedes": [pnpm_ref(a)]})
except Killed:
    pass
service.persist = real
print("A. replace a CLAUDE.md line, interrupted:")
show(a, "after the interruption")
hooks.session_start(a, {"session_id": "s2", "source": "startup"})
show(a, "after the next session start")
print("     undo ->", a.undo())

# B. forget an item that lives in CLAUDE.md, killed between store save and CLAUDE.md edit
a = setup()
out = rec(a, statement="Use bun for all package scripts", resolution={"supersedes": [pnpm_ref(a)]})
service.persist = dies_on_claude_md
try:
    a.forget(out["item"])
except Killed:
    pass
service.persist = real
print("B. forget a rule that lives in CLAUDE.md, interrupted:")
hooks.session_start(a, {"session_id": "s3", "source": "startup"})
show(a, "after the next session start")
