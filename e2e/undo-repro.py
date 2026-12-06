"""Repro: undo of an older change restores a rule while a newer replacement is active; and a plain
# Run: python3 -I e2e/undo-repro.py  (-I: e2e/inspect.py would shadow the standard inspect module)
`undo` in session A reverts session B's later change."""
import json, sys
import os; H = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "solution"); sys.path.insert(0, H); sys.path.insert(0, os.path.join(H, "tests"))
from test_lifecycle import repo, app_for, rec, Clock, DAY
from norma.service import Norma
from norma.secrets import SecretGuard

def active(app):
    return [(i["id"], i["statement"]) for i in json.loads(app.paths.knowledge.read_text())["items"] if i["status"] == "active"]

root = repo(); a = app_for(root)
x = rec(a, statement="Deploy with make deploy-v1.", scope={})["item"]
y = rec(a, statement="Deploy with make deploy-v2.", scope={}, resolution={"supersedes": [x]})["item"]
z = rec(a, statement="Deploy with make deploy-v3.", scope={}, resolution={"supersedes": [y]})["item"]
print("1. before undo:", active(a))
print("   undo", x, "->", a.undo(x))
print("   after: ", active(a))

root = repo()
A = Norma(root, guard=SecretGuard(root, environ={}), now=Clock(DAY), session_id="sA")
B = Norma(root, guard=SecretGuard(root, environ={}), now=Clock(DAY), session_id="sB")
r1 = rec(A, statement="Use pnpm for installs.", scope={})["item"]
r2 = rec(B, statement="Never edit generated files in gen/.", scope={"paths": ["gen/**"]})["item"]
print("2. session A recorded", r1, "; session B then recorded", r2)
print("   session A runs `norma undo` (meaning its own change) ->", A.undo())
print("   active now:", active(A))
