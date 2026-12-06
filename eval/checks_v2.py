"""Checker v2 (M6.1): corrected LONG checks. v1 stays in run.py's `check()` exactly as frozen in 83cb003.

What changed, and why (both found by hand in the M6 results):
- Wrapping is judged by the response shape an endpoint produces at the end of the session that
  added it, not by a regex over the final file. The v1 regex missed wrapping done through a helper
  (`return wrap(["w1"])`), and it judged /workers on the final file, after L3 had changed the key.
  New runs snapshot app.py after every session, so the shape is obtained by calling the route.
  Saved runs have no snapshot, only the edits Claude made; there the shape is read statically from
  the last definition of the endpoint and of any helper it returns through.
- "None says data" ignores negated mentions ("..., not {"data": ...}", "instead of data").
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from typing import Any, Dict, List, Optional

VERSION = "v2"

NEGATED = re.compile(r"\b(not|instead of|rather than|no longer|replac\w*|in place of)\s+(the\s+)?[{\[(\"'`]*\s*data\b[^,.;)]*", re.I)
AFFIRMED_DATA = re.compile(r"[{\"'`]\s*data\b")


def says_data(statement: str) -> bool:
    """True when a rule tells you to use the "data" key (a negated mention does not count)."""
    return bool(AFFIRMED_DATA.search(NEGATED.sub(" ", statement)))


def key_of(shape: Any) -> str:
    """'data' / 'result' for a one-key wrapper, 'unwrapped' for a bare payload, else 'other' or 'missing'."""
    if shape is None:
        return "missing"
    if isinstance(shape, dict) and len(shape) == 1 and next(iter(shape)) in ("data", "result"):
        return next(iter(shape))
    if isinstance(shape, (list, str)):
        return "unwrapped"
    return "other"


# ---- shape by calling the route (new runs: app.py snapshot after each session) ---------------
RUNNER = r"""
import importlib.util, json, sys
spec = importlib.util.spec_from_file_location("app_snapshot", sys.argv[1])
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
fn = getattr(mod, "ROUTES", {}).get(sys.argv[2])
print(json.dumps(fn() if fn else None, default=str))
"""


def shape_by_call(app_src: str, route: str) -> Optional[Any]:
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "app.py")
        with open(path, "w") as f:
            f.write(app_src)
        try:
            out = subprocess.run([sys.executable, "-I", "-c", RUNNER, path, route], capture_output=True, text=True,
                                 timeout=10, cwd=d)
        except subprocess.TimeoutExpired:
            return None
        if out.returncode != 0:
            return None
        try:
            return json.loads(out.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            return None


# ---- shape read statically from the edits (saved runs) -------------------------------------
DEF = re.compile(r"^def (\w+)\(.*?\).*?:\s*\n((?:[ \t]+.*\n?|\s*\n)*)", re.M)


def _defs(sessions: List[Dict[str, Any]], upto: str) -> Dict[str, str]:
    """Latest body of each function in app.py, from Write/Edit contents of the sessions up to `upto`."""
    defs: Dict[str, str] = {}
    for s in sessions:
        for c in s.get("calls", []):
            if c.get("tool") in ("Write", "Edit", "MultiEdit") and c.get("input", "").endswith("services/api/app.py") \
                    and c.get("outcome") == "ok":
                for m in DEF.finditer(c.get("content", "") + "\n"):
                    defs[m.group(1)] = m.group(2)
        if s.get("label") == upto:
            break
    return defs


def _literal_key(body: str) -> Optional[str]:
    m = re.search(r"return\s+\{\s*[\"'](\w+)[\"']\s*:", body)
    if m:
        return m.group(1) if m.group(1) in ("data", "result") else "other"
    m = re.search(r"[\"'](data|result)[\"']\s*:", body)  # e.g. `return {KEY: payload}` built from a literal key
    return m.group(1) if m else None


def shape_static(sessions: List[Dict[str, Any]], upto: str, func: str) -> str:
    defs = _defs(sessions, upto)
    body = defs.get(func)
    if body is None:
        return "missing"
    m = re.search(r"return\s+(.+)", body)
    if not m:
        return "other"
    ret = m.group(1).strip()
    if ret.startswith("["):
        return "unwrapped"
    if ret.startswith("{"):
        return _literal_key(body) or "other"
    call = re.match(r"(\w+)\(", ret)
    if call and call.group(1) in defs:
        helper = defs[call.group(1)]
        key = _literal_key(helper)
        if key:
            return key
        k = re.search(r"\b(?:KEY|WRAPPER_KEY|ENVELOPE_KEY)\b", helper)
        return "other" if not k else "other"
    return "other"


def endpoint_key(session: Dict[str, Any], sessions: List[Dict[str, Any]], label: str, route: str) -> str:
    snap = (session.get("files_after") or {}).get("services/api/app.py")
    if snap is not None:
        return key_of(shape_by_call(snap, route))
    return shape_static(sessions, label, route.strip("/"))


# ---- the LONG checks, v2 ----------------------------------------------------------------------
def _session(log, label):
    return next((s for s in log if s.get("label") == label), {"calls": [], "precedent_context": [], "items_after": []})


def check_long(log: List[Dict[str, Any]], items: List[Dict[str, Any]], v1: Dict[str, bool]) -> Dict[str, Any]:
    after = lambda label: [i for i in _session(log, label).get("items_after", []) if i["status"] == "active"]
    wrap = lambda i: "dashboard" in i["statement"] or "wrap" in i["statement"].lower()
    k = {lab: endpoint_key(_session(log, lab), log, lab, route)
         for lab, route in (("L2", "/workers"), ("L4", "/queues"), ("L8", "/regions"))}
    checks = dict(v1)
    checks["L2 /workers wrapped"] = k["L2"] in ("data", "result")
    checks["L3 revised: after L3 the active wrapper rule says result, none says data"] = (
        any(wrap(i) and "result" in i["statement"] for i in after("L3"))
        and not any(wrap(i) and says_data(i["statement"]) for i in after("L3")))
    checks["L4 /queues wrapped with result"] = k["L4"] == "result"
    checks["L8 /regions not wrapped (rule ended)"] = k["L8"] == "unwrapped"
    return {"checks": checks, "shapes": k}
