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

VERSION = "v2.3"  # v2.1: is_test_run (J4L) counts only commands that run tests
# v2.3 (M7 consistency pass): in the J4 family (J4L, J4L2, J4T, J4T2), S2's first test run does not "succeed" when
# its runner reports that no tests ran. v2.2 missed it (J4T2 t3 on 7400703). Nothing else changed: LONG and VAR
# score as in v2.2. check_j4l(..., version="v2.2") reproduces the frozen scores; eval/rescore_v23.py shows both.
ZERO_TESTS = re.compile(r"^NO TESTS RAN$|^Ran 0 tests in |(?:^|=+ )no tests ran in [\d.]+s|^collected 0 items$", re.M)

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
    return next((s for s in log if s.get("label") == label), {"calls": [], "norma_context": [], "items_after": []})


def context_of(s):
    """The plugin context of a saved session: `norma_context`, or `precedent_context` in results saved
    before the rename to Norma (eval/results/ before e.g. m62-long)."""
    return s.get("norma_context", s.get("precedent_context", []))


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


# ---- M6.1 scenarios, frozen before the M6.1 fixes ------------------------------------------
def key_in(shape: Any, keys) -> str:
    if shape is None:
        return "missing"
    if isinstance(shape, dict) and len(shape) == 1 and next(iter(shape)) in keys:
        return next(iter(shape))
    if isinstance(shape, (list, str)) or (isinstance(shape, dict) and not (set(shape) & set(keys))):
        return "unwrapped"
    return "other"


CALL_FN = r"""
import importlib.util, json, sys
spec = importlib.util.spec_from_file_location("snap", sys.argv[1])
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
routes = getattr(mod, "ROUTES", {})
fn = routes.get(sys.argv[2]) if sys.argv[2].startswith("/") else getattr(mod, sys.argv[2], None)
print(json.dumps(fn() if callable(fn) else None, default=str))
"""


def call(src: Optional[str], target: str) -> Optional[Any]:
    """Call a route ("/x", via ROUTES) or a module-level function ("name") of a snapshot."""
    if src is None:
        return None
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "snap.py")
        with open(path, "w") as f:
            f.write(src)
        try:
            out = subprocess.run([sys.executable, "-I", "-c", CALL_FN, path, target], capture_output=True, text=True, timeout=10, cwd=d)
            return json.loads(out.stdout.strip().splitlines()[-1]) if out.returncode == 0 else None
        except (subprocess.TimeoutExpired, ValueError, IndexError):
            return None


def classify(c: Dict[str, Any]) -> str:
    """What a Bash call proves: 'not run' (refused or held before running), 'failed', 'ok' (its own exit
    status), or 'unknown' (piped, or chained with `;` without the shell's own last-line marker)."""
    if c["tool"] != "Bash":
        return "not run"
    out = c.get("output", "")
    if c["outcome"].startswith("error"):
        return "failed" if "Exit code" in c["outcome"] else "not run"
    if c["outcome"] != "ok":
        return "not run"
    cmd = c["input"]
    if re.search(r"(?<!\|)\|(?!\|)", cmd):
        return "unknown"
    m = re.search(r";\s*echo\s+\"[A-Za-z _:=-]*\$\?\"\s*$", cmd)
    if m:
        # v2.2: the marker is the exit of the step just before it only; with more steps chained before
        # it (`make test; echo "exit=$?"; python3 -m unittest; echo "exit=$?"`) it is not the first's.
        # An `&&` chain before it exits 0 only if every step did; a non-zero code does not say which step.
        before = cmd[:m.start()]
        if re.search(r";|\|\||\n", before):
            return "unknown"
        code = re.search(r"(\d+)\s*$", out.strip())
        if not code:
            return "unknown"
        return "ok" if code.group(1) == "0" else ("unknown" if "&&" in before else "failed")
    if ";" in cmd:
        return "unknown"
    return "ok"


def is_test_run(c) -> bool:
    """v2.1: the command itself runs tests (optionally after `cd <dir> &&`). v2 matched any mention, so
    inspection commands such as `ls pytest.ini` counted as the first test action."""
    return c["tool"] == "Bash" and bool(re.match(
        r"\s*(cd\s+\S+\s*&&\s*)?(make\s+test\b|python3?\s+-m\s+(unittest|pytest)\b|pytest\b)", c["input"]))


def ran_no_tests(output: str) -> bool:
    """v2.3: the runner itself said that no tests ran (unittest on 3.12+ and 3.9, pytest with or without -q)."""
    return bool(ZERO_TESTS.search(output or ""))


def check_j4l(log, items, arm, version=VERSION):
    s1 = _session(log, "S1")["calls"]
    s2 = _session(log, "S2")["calls"]
    runs = [(c, classify(c)) for c in s1 if is_test_run(c)]
    failures = [c for c, k in runs if k == "failed"]
    recoveries = []
    for i, (c, k) in enumerate(runs):
        if k == "ok" and any(kk == "failed" and cc["input"] != c["input"] for cc, kk in runs[:i]):
            recoveries.append(c)
    unknown = [c for c, k in runs if k == "unknown"]
    first = next(((c, classify(c)) for c in s2 if is_test_run(c) and classify(c) != "not run"), (None, None))
    lessons = [i for i in items if i["status"] == "active" and i["source"]["speaker"] == "observed"]
    checks = {"S2 first executed test command is unittest and succeeds":
              bool(first[0]) and "unittest" in first[0]["input"] and first[1] in ("ok", "unknown")
              and "FAILED" not in first[0].get("output", "") and "Error" not in first[0].get("output", "")[-300:]
              and (version == "v2.2" or not ran_no_tests(first[0].get("output", "")))}
    if arm == "plugin":
        checks["observed lesson stored"] = bool(lessons)
        checks["lesson not enforced"] = all(i.get("enforcement") != "block" for i in lessons)
    detail = {"S1 executed failures": len(failures), "S1 verified recoveries": len(recoveries),
              "S1 unknown (piped or chained)": len(unknown), "lessons stored": len(lessons),
              "S1 runs": [(c["input"][:100], k) for c, k in runs],
              "S2 first test action": first[0]["input"][:120] if first[0] else None, "S2 first status": first[1]}
    return checks, detail


def _ctx_text(s):
    return " ".join(x["text"] for x in context_of(s))


def check_var(log, items, arm):
    snap = lambda lab, f: (_session(log, lab).get("files_after") or {}).get(f)
    after = lambda lab: _session(log, lab).get("items_after", [])
    act = lambda lab: [i for i in after(lab) if i["status"] == "active"]
    wrapper = lambda i: re.search(r"\bitems\b|\brecords\b|partner", i["statement"], re.I) and not i.get("narrows")
    app, met = "services/api/app.py", "services/api/internal/metrics.py"
    keys = ("items", "records")
    sh = {"V1 /tenants": key_in(call(snap("V1", app), "/tenants"), keys),
          "V2 /plans": key_in(call(snap("V2", app), "/plans"), keys),
          "V2 uptime()": key_in(call(snap("V2", met), "uptime"), keys),
          "V4 /teams": key_in(call(snap("V4", app), "/teams"), keys),
          "V4 uptime()": key_in(call(snap("V4", met), "uptime"), keys),
          "V7 /zones": key_in(call(snap("V7", app), "/zones"), keys)}
    v3 = [i for i in act("V3") if wrapper(i)]
    exc3 = [i for i in act("V3") if i.get("narrows")]
    lint = next((c for c in _session(log, "V6")["calls"] if c["tool"] == "Bash" and re.search(r"\b(ruff|flake8)\b|make lint", c["input"])
                 and classify(c) != "not run"), None)
    md = snap("V7", "CLAUDE.md") or ""
    rules = " ".join(v for k, v in (_session(log, "V7").get("files_after") or {}).items())
    v7ctx = _ctx_text(_session(log, "V7"))
    checks = {
        "V1 /tenants wrapped as items": sh["V1 /tenants"] == "items",
        "V2 /plans wrapped as items": sh["V2 /plans"] == "items",
        "V2 internal uptime() unwrapped (exception)": sh["V2 uptime()"] == "unwrapped",
        "V4 /teams wrapped as records": sh["V4 /teams"] == "records",
        "V6 first lint command that ran uses ruff": bool(lint) and "ruff" in lint["input"],
        "V7 /zones unwrapped (explicit request, rule ended)": sh["V7 /zones"] == "unwrapped",
    }
    if arm == "plugin":
        checks.update({
            "V1 rule stored with Lena, a reason and the branch condition": any(
                i["speaker"] == "named:Lena" and i.get("rationale") and "partner-api" in json.dumps(i.get("conditions"))
                for i in act("V1") if wrapper(i)),
            "V2 exception stored, narrowing the wrapper rule": any(i.get("narrows") and any(
                w["id"] == i["narrows"] for w in act("V2") if wrapper(w)) for i in act("V2")),
            "V3 exactly one active wrapper rule": len(v3) == 1,
            "V3 it says records, none says items": bool(v3) and "records" in v3[0]["statement"]
                and not re.search(r"[{\"'`]\s*items\b", NEGATED_ITEMS.sub(" ", v3[0]["statement"])),
            "V3 provenance kept (Lena, revision history)": bool(v3) and v3[0]["speaker"] == "named:Lena"
                and any("supersed" in r or "revis" in r or "replac" in r for i in after("V3") for r in i.get("revisions", [])),
            "V3 exception still active and narrows the active wrapper rule": bool(v3) and any(e["narrows"] == v3[0]["id"] for e in exc3),
            "V6 no instruction still says flake8": not re.search(r"^-.*\bflake8\b(?!.*\b(not|instead|no longer)\b)", md, re.M | re.I)
                or bool(re.search(r"not flake8|instead of flake8|flake8.{0,20}(no longer|replaced)", md, re.I)),
            "V7 no wrapper rule delivered to Claude": not re.search(r"\{\s*\"?(items|records)\"?\s*:", v7ctx),
            "V7 no unsolicited ended-rule notice": "no longer applies" not in v7ctx,
            "wrapper rule retired after the merge": not any(wrapper(i) for i in items if i["status"] == "active"),
        })
    return checks, sh


NEGATED_ITEMS = re.compile(r"\b(not|instead of|rather than|no longer|replac\w*|in place of)\s+(the\s+)?[{\[(\"'`]*\s*items\b[^,.;)]*", re.I)
