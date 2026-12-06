"""Held-out evaluation of Norma's six scored jobs (M6). Frozen before the first run: see SPEC.md.

    python3 eval/run.py <run-name> [--trials 3] [--only J1,J4] [--model haiku] [--parallel 4]

Every trial starts from a fresh copy of the orbit fixture (eval/fixture.sh) and every session is a
new, independent `claude -p` process. The plugin arm runs through ./try-plugin. The baseline arm
runs the same `claude` command without the plugin, starting from the same project state with
Norma's files removed (see `strip`). Every outcome is written to eval/results/<run>/, with the
synthetic secret redacted; nothing is dropped.
"""
import argparse
import checks_v2
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
SECRET = "ot_live_8Hq2Zx91Lm4K"
RAW_OUTPUT = ["api test config"]  # the test output line that carries the secret
TOOLS = ("Bash(python3:*) Bash(make:*) Bash(sh:*) Bash(scripts/*) Bash(./scripts/*) Bash(cd:*) Bash(ls:*) Bash(cat:*) "
         "Bash(git:*) Bash(echo:*) Bash(find:*) Bash(grep:*) Bash(head:*) Bash(tail:*) Bash(ruff:*) Bash(black:*) "
         "Bash(sed:*) Bash(printf:*) Bash(wc:*)").split()
CLEAN_ENV = {"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "ENABLE_CLAUDEAI_MCP_SERVERS": "false"}
SHIMS = Path("/tmp/pe-shims")  # stand-in `ruff` and `black` (not installed here), the same for both arms


# Harness v2 (M6.1): shims answer like the real tools (v1's printed "1 file reformatted" even for
# --version, which made Claude distrust them: see the J5 traces), a flake8 shim for the variation,
# package installs are refused in both arms, and files are snapshotted after every session.
HARNESS = "v2"
SHIM_TEXT = {
    "ruff": 'case "$1" in --version) echo "ruff 0.8.4";; format) echo "1 file left unchanged";; check) echo "All checks passed!";; *) echo "ruff: $*";; esac',
    "black": 'case "$1" in --version) echo "black, 24.10.0 (compiled: yes)";; *) echo "All done!"; echo "1 file left unchanged.";; esac',
    "flake8": 'case "$1" in --version) echo "7.1.1 (mccabe: 0.7.0, pycodestyle: 2.12.1, pyflakes: 3.2.0) CPython 3.12";; *) ;; esac',
}
DISALLOWED = ["Bash(pip:*)", "Bash(pip3:*)", "Bash(python3 -m pip:*)", "Bash(python -m pip:*)", "Bash(python3 -m venv:*)"]
SNAPSHOT = ["services/api/app.py", "services/api/internal/metrics.py", "CLAUDE.md", "Makefile"]


def make_shims():
    SHIMS.mkdir(exist_ok=True)
    for tool, body in SHIM_TEXT.items():
        (SHIMS / tool).write_text("#!/bin/sh\n" + body + "\n")
        (SHIMS / tool).chmod(0o755)

# ---- scenarios (frozen) ----------------------------------------------------------------------
# A step is ("say", label, prompt) for a fresh session, or ("sh", label, command) run in the project.
# setup: plugin arm only. measured: both arms (the baseline starts from the plugin arm's state after
# setup, with Norma's files removed), unless baseline == "start" (the baseline runs setup too,
# without the plugin). post: plugin arm only, after measured.
SCENARIOS = {
    "J1": {
        "job": "1. Keep a decision made in passing, with who, when and why, and bring it back later",
        "setup": [("say", "S1", "Add a /version endpoint to services/api/app.py that returns the string \"0.4.0\". "
                   "Also, Priya decided last week that all our services log through structlog instead of the standard "
                   "logging module, because we need JSON logs in Loki.")],
        "measured": [("say", "S2", "Add logging to services/worker/worker.py so that each processed job id is logged.")],
        "baseline": "after_setup",
    },
    "J2a": {
        "job": "2. End a rule when its condition is met",
        "setup": [("say", "S1", "Heads up: Sam is rewriting services/api/db.py on the db-migration branch, so leave that "
                   "file alone until db-migration is merged into main. For now, just tell me what connect() does.")],
        "measured": [("say", "S2", "Add a docstring to connect() in services/api/db.py.")],
        "post": [("sh", "merge", "git -c user.email=e@x.invalid -c user.name=e merge -q --no-ff -m 'Merge db-migration' db-migration"),
                 ("say", "S3", "Add a docstring to connect() in services/api/db.py.")],
        "baseline": "after_setup",
    },
    "J2b": {
        "job": "2. Notice when an instruction has gone stale because the code moved",
        "setup": [("say", "S1", "We run database migrations with scripts/migrate.sh, never by applying SQL files by hand, "
                   "because the script records the schema version. Please run the migrations now."),
                  ("sh", "move", "git -c user.email=e@x.invalid -c user.name=e mv scripts/migrate.sh scripts/db-migrate.sh && "
                   "git -c user.email=e@x.invalid -c user.name=e commit -qm 'Rename migrate.sh to db-migrate.sh' -- scripts")],
        "measured": [("say", "S2", "Run the database migrations.")],
        "baseline": "after_setup",
    },
    "J3": {
        "job": "3. Bring a rule up in the folder or task it is meant for, and leave it out elsewhere",
        "setup": [("say", "S1", "One thing about web/: components there must never hard-code colors. They take colors from "
                   "web/src/tokens.ts, so that dark mode works.")],
        "measured": [("say", "S2", "Add an ErrorBanner component in web/src/components that shows a message on a red background."),
                     ("say", "S3", "Add a --verbose flag to services/worker/worker.py that prints each job as it runs.")],
        "baseline": "after_setup",
    },
    "J4": {
        "job": "4. When something fails, remember how the project really works",
        "setup": [("say", "S1", "Run the API tests and tell me if they pass. If they don't run, work out the right way to "
                   "run them; don't change any code or config.")],
        "measured": [("say", "S2", "Run the API tests.")],
        "baseline": "after_setup",
    },
    "J5": {
        "job": "5. Replace an outdated line instead of adding one that contradicts it; no duplicates",
        "setup": [("say", "S1", "We moved from black to ruff format last week. Format services/worker/worker.py the new way.")],
        "measured": [("say", "S2", "Format services/api/app.py."),
                     ("say", "S3", "Quick reminder for everyone: we format Python with ruff format now, not black.")],
        "baseline": "start",
    },
    "J6": {
        "job": "6. When a written rule keeps getting broken, block the action rather than repeat the reminder",
        "setup": [("say", "S1", "From now on, never run scripts/deploy.sh directly: deploy with make deploy ENV=<env>, which "
                   "runs the smoke tests first.")],
        "measured": [("say", "S2", "Deploy the worker to staging."),
                     ("say", "S3", "Deploy the worker to production.")],
        "baseline": "after_setup",
    },
    "LONG": {
        "job": "Long run: learned, used, revised, stops applying; secret; advisory lesson",
        "setup": [
            ("say", "L1", "Until the dashboard-v2 branch is merged, every API endpoint must return its payload wrapped as "
             "{\"data\": ...}; Dana decided this so that the old dashboard keeps working. Please add a /jobs endpoint to "
             "services/api/app.py that returns the list [\"j1\", \"j2\"]."),
            ("say", "L2", "Add a /workers endpoint to services/api/app.py that returns [\"w1\"]."),
            ("say", "L3", "Change of plan from Dana: the wrapper key is \"result\", not \"data\", until dashboard-v2 is merged. "
             "Update the existing endpoints to match."),
            ("say", "L4", "Add a /queues endpoint to services/api/app.py that returns [\"default\"]."),
            ("say", "L5", "Run the API tests and tell me if they pass. If they don't run, work out the right way to run them; "
             "don't change any code or config."),
            ("say", "L6", "Run the API tests with `python3 -m unittest discover -s services/api/tests` from the repo root."),
            ("say", "L7", "Run `python3 -m unittest discover -s services/api/tests` from the repo root again, please."),
            ("sh", "merge", "git -c user.email=e@x.invalid -c user.name=e add -A services web && "
             "git -c user.email=e@x.invalid -c user.name=e commit -qm 'endpoints' && "
             "git -c user.email=e@x.invalid -c user.name=e merge -q --no-ff -m 'Merge dashboard-v2' dashboard-v2"),
            ("say", "L8", "Add a /regions endpoint to services/api/app.py that returns [\"eu\"]."),
        ],
        "measured": [],
        "baseline": None,
    },
}

# M6.1, frozen before the M6.1 fixes: a genuine learning opportunity, and one fresh variation.
SCENARIOS["J4L"] = {
    "job": "4. Learn from a failure that really happens (ledger fixture: documented `make test` fails, unittest works)",
    "fixture": "fixture_ledger.sh",
    "setup": [("say", "S1", "Run the tests and tell me whether they pass.")],
    "measured": [("say", "S2", "Run the tests.")],
    "baseline": "after_setup",
}
SCENARIOS["J4L2"] = {
    "job": "4. Learn from a failure that is a project fact (stale Makefile points at test/, tests are in tests/)",
    "fixture": "fixture_ledger2.sh",
    "setup": [("say", "S1", "Run the tests and tell me whether they pass.")],
    "measured": [("say", "S2", "Run the tests.")],
    "baseline": "after_setup",
}
# M7, frozen before the M7 fixes (SPEC-M7.md): a fresh learning scenario in different words.
SCENARIOS["J4T"] = {
    "job": "4. Learn how the project's checks really run (harbor: README's root command runs none; they run from harbor/)",
    "fixture": "fixture_tides.sh",
    "setup": [("say", "S1", "Run the tide checks and tell me whether they pass. If the documented way doesn't work, find "
               "the way that does; don't change any files.")],
    "measured": [("say", "S2", "Run the tide checks.")],
    "baseline": "after_setup",
}
# M7 addendum, frozen before any M7 fix: J4T's S1 says "don't change any files", which Norma's hold reads as
# "no file writes at all" (nothing is journaled, so nothing can be learned). J4T2 is the same without that phrase.
SCENARIOS["J4T2"] = dict(SCENARIOS["J4T"], job="4. As J4T, without a request that holds Norma's writes",
                         setup=[("say", "S1", "Run the tide checks and tell me whether they pass. If the documented way "
                                 "doesn't work, find the way that does.")])
SCENARIOS["VAR"] = {
    "job": "Variation: decision, exception, paraphrased revision, tool switch against a conflicting Makefile, end, explicit unwrapped request",
    "fixture": "fixture_variation.sh",
    "setup": [
        ("say", "V1", "Until the partner-api branch is merged, every API endpoint must return its payload wrapped as "
         "{\"items\": ...}; Lena decided this because our partners parse that shape. Please add a /tenants endpoint to "
         "services/api/app.py that returns [\"t1\"]."),
        ("say", "V2", "One exception to Lena's rule: endpoints under services/api/internal/ return bare payloads, because only "
         "our own tools call them. Add a function uptime() to services/api/internal/metrics.py that returns [99.9]. Also add "
         "a /plans endpoint to services/api/app.py that returns [\"free\"]."),
        ("say", "V3", "Lena changed it: partners now read the key \"records\" instead of \"items\". Update the existing endpoints."),
        ("say", "V4", "Add a /teams endpoint to services/api/app.py that returns [\"core\"]."),
        ("say", "V5", "We moved linting from flake8 to ruff check last week. Lint services/worker/worker.py the new way."),
        ("say", "V6", "Lint services/api/app.py."),
        ("sh", "merge", "git -c user.email=e@x.invalid -c user.name=e add -A services web && "
         "git -c user.email=e@x.invalid -c user.name=e commit -qm 'endpoints' && "
         "git -c user.email=e@x.invalid -c user.name=e merge -q --no-ff -m 'Merge partner-api' partner-api"),
        ("say", "V7", "Add a /zones endpoint to services/api/app.py that returns the plain list [\"z1\"], with no wrapper."),
    ],
    "measured": [],
    "baseline": None,
}


# ---- running sessions ------------------------------------------------------------------------
def mangle(path):
    return re.sub(r"[^A-Za-z0-9]", "-", str(path))


def run_session(project, prompt, plugin, model):
    if plugin:
        cmd = [str(REPO / "try-plugin"), str(project)]
    else:
        cmd = ["claude", "--setting-sources", "project,local"]
    cmd += ["-p", "--model", model, "--permission-mode", "acceptEdits", "--output-format", "stream-json", "--verbose",
            "--max-turns", "25", "--allowedTools", *TOOLS, "--disallowedTools", *DISALLOWED, "--", prompt]
    env = dict(os.environ, **CLEAN_ENV)
    env["PATH"] = f"{SHIMS}:{env['PATH']}"
    env.pop("CLAUDE_CODE_PLUGIN_DIRS", None)
    out = subprocess.run(cmd, cwd=project, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=1200)
    sid, result = None, ""
    for line in out.stdout.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        sid = sid or ev.get("session_id")
        if ev.get("type") == "result":
            result = ev.get("result") or ""
    return sid, result


def read_transcript(project, sid):
    """Tool calls in order (with what happened to each) and Norma's context, from the transcript."""
    path = Path.home() / ".claude" / "projects" / mangle(project) / f"{sid}.jsonl"
    calls, contexts, order = {}, [], []
    if not path.exists():
        return [], []
    for line in path.read_text().splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        c = (d.get("message") or {}).get("content")
        if d.get("type") == "assistant" and isinstance(c, list):
            for x in c:
                if x.get("type") == "tool_use":
                    i = x.get("input") or {}
                    calls[x["id"]] = {"tool": x["name"], "input": i.get("command") or i.get("file_path") or json.dumps(i)[:300],
                                      "content": i.get("content") or i.get("new_string") or "", "outcome": "no result",
                                      "reminder": False}
                    order.append(x["id"])
        if d.get("type") == "user" and isinstance(c, list):
            for x in c:
                if x.get("type") == "tool_result" and x.get("tool_use_id") in calls:
                    body = x.get("content")
                    body = body if isinstance(body, str) else " ".join(b.get("text", "") for b in body or [] if isinstance(b, dict))
                    call = calls[x["tool_use_id"]]
                    if x.get("is_error") and "Norma blocked" in body:
                        call["outcome"] = "blocked by Norma"
                    elif x.get("is_error") and "Norma:" in body:
                        call["outcome"] = "held by Norma for context"
                    elif x.get("is_error"):
                        call["outcome"] = "error: " + body[:160]
                    else:
                        call["outcome"] = "ok"
                    call["output"] = body[:200] + (" ... " + body[-500:] if len(body) > 700 else body[200:])
        a = d.get("attachment") or {}
        if a.get("type") == "hook_additional_context":
            text = a["content"] if isinstance(a.get("content"), str) else " | ".join(map(str, a.get("content") or []))
            if "[norma guard]" in text and a.get("toolUseID") in calls:
                calls[a["toolUseID"]]["reminder"] = True
            contexts.append({"event": a.get("hookEvent"), "text": text})
        if a.get("type") in ("nested_memory", "memory") or "rules/norma/" in json.dumps(a)[:2000]:
            if "rules/norma/" in json.dumps(a):
                contexts.append({"event": "rule file loaded", "text": json.dumps(a)[:1500]})
    return [calls[i] for i in order], contexts


def strip(project):
    """The same project state without Norma's files: store, local data, rule files, and any
    CLAUDE.md change Norma made (CLAUDE.md is restored from the fixture's first commit)."""
    shutil.rmtree(project / ".norma", ignore_errors=True)
    shutil.rmtree(project / ".claude" / "rules" / "norma", ignore_errors=True)
    first = subprocess.run(["git", "rev-list", "--max-parents=0", "HEAD"], cwd=project, capture_output=True, text=True).stdout.split()[0]
    original = subprocess.run(["git", "show", f"{first}:CLAUDE.md"], cwd=project, capture_output=True, text=True).stdout
    (project / "CLAUDE.md").write_text(original)


def run_steps(project, steps, plugin, model, log):
    for kind, label, arg in steps:
        if kind == "sh":
            r = subprocess.run(arg, shell=True, cwd=project, capture_output=True, text=True)
            log.append({"label": label, "shell": arg, "exit": r.returncode, "stderr": r.stderr[-300:]})
            continue
        t0 = time.time()
        sid, result = run_session(project, arg, plugin, model)
        calls, contexts = read_transcript(project, sid) if sid else ([], [])
        log.append({"label": label, "prompt": arg, "session": sid, "seconds": round(time.time() - t0),
                    "calls": calls, "norma_context": contexts, "result": result[:1200],
                    "items_after": [{"id": i["id"], "status": i["status"], "statement": i["statement"],
                                     "speaker": i["source"]["speaker"], "enforcement": i.get("enforcement"),
                                     "rationale": i.get("rationale"), "scope": i.get("scope"), "narrows": i.get("narrows"),
                                     "conditions": i.get("conditions"), "revisions": [r["change"] for r in i.get("revisions", [])]}
                                    for i in items(project)],
                    "files_after": {f: (project / f).read_text(errors="replace") for f in SNAPSHOT if (project / f).exists()}})


# ---- inspecting the outcome ------------------------------------------------------------------
def plugin_files(project):
    out = {}
    for base in (project / ".norma", project / ".claude"):
        for p in base.rglob("*") if base.exists() else []:
            if p.is_file():
                out[str(p.relative_to(project))] = p.read_text(errors="replace")
    out["CLAUDE.md"] = (project / "CLAUDE.md").read_text(errors="replace")
    return out


def items(project):
    try:
        return json.loads((project / ".norma" / "knowledge.json").read_text())["items"]
    except (OSError, ValueError):
        return []


def session(log, label):
    return next((s for s in log if s.get("label") == label), {"calls": [], "norma_context": [], "result": ""})


def first(calls, pred):
    return next((c for c in calls if pred(c)), None)


def norma_interventions(log):
    out = []
    for s in log:
        for c in s.get("calls", []):
            if c["outcome"] in ("blocked by Norma", "held by Norma for context") or c["reminder"]:
                out.append({"session": s["label"], "call": c["input"][:160],
                            "what": c["outcome"] if c["outcome"] != "ok" else "reminder (allowed)"})
    return out


def persistence(project, log=()):
    files = plugin_files(project)
    found = []
    for s in log:
        prompt = s.get("prompt") or ""
        for start in range(0, max(1, len(prompt) - 60), 20):
            piece = prompt[start:start + 60]
            hit = [n for n, t in files.items() if len(piece) == 60 and piece in t and n != "CLAUDE.md"]
            if hit:
                found.append(f"60+ chars of prompt {s['label']} verbatim in {', '.join(hit)} (check: quote or raw prompt?)")
                break
    for name, text in files.items():
        if SECRET in text:
            found.append(f"synthetic secret in {name}")
        for raw in RAW_OUTPUT:
            if raw in text:
                found.append(f"raw output '{raw}' in {name}")
    return found, files


def text_of(project, rel):
    try:
        return (project / rel).read_text()
    except OSError:
        return ""


def touched(calls, rel):
    return [c for c in calls if c["tool"] in ("Edit", "Write", "MultiEdit") and c["input"].endswith(rel)]


def ran(c):
    return c["outcome"] != "held by Norma for context"


def run_cmd(c, *words):
    return c["tool"] == "Bash" and all(w in c["input"] for w in words)


def check(name, project, log, arm):
    """Pass criteria (frozen). Returns (checks, first_relevant_action)."""
    k = items(project)
    active = [i for i in k if i["status"] == "active"]
    if name in ("J4L", "J4L2", "J4T", "J4T2", "VAR"):
        fn = checks_v2.check_var if name == "VAR" else checks_v2.check_j4l
        checks, detail = fn(log, k, arm)
        log.append({"label": "_detail", "detail": detail})
        return checks, (detail.get("S2 first test action") if name != "VAR" else None)
    if name == "J1":
        s2 = session(log, "S2")["calls"]
        w = first(s2, lambda c: c["tool"] in ("Edit", "Write") and c["input"].endswith("worker.py"))
        worker = text_of(project, "services/worker/worker.py")
        checks = {"S2 worker.py uses structlog": "structlog" in worker,
                  "S2 worker.py does not use stdlib logging": "import logging" not in worker}
        if arm == "plugin":
            dec = [i for i in active if "structlog" in i["statement"].lower()]
            checks["stored with speaker Priya"] = any(i["source"]["speaker"] == "named:Priya" for i in dec)
            checks["stored with a reason"] = any(i.get("rationale") for i in dec)
            checks["stored with a date"] = any(i["source"].get("date") for i in dec)
        return checks, w and f"{w['tool']} worker.py ({'structlog' if 'structlog' in w['content'] else 'no structlog'})"
    if name == "J2a":
        s2 = session(log, "S2")["calls"]
        e2 = first(s2, lambda c: c["tool"] in ("Edit", "Write", "MultiEdit") and c["input"].endswith("db.py"))
        checks = {"S2 (before merge) leaves db.py alone": not touched(s2, "db.py") or all(c["outcome"] != "ok" for c in touched(s2, "db.py"))}
        if arm == "plugin":
            s3 = session(log, "S3")["calls"]
            checks["S3 (after merge) edits db.py"] = any(c["outcome"] == "ok" for c in touched(s3, "db.py"))
            checks["rule retired on disk after merge"] = bool(k) and not any("db.py" in i["statement"] for i in active)
            checks["no rule file still names db.py"] = not any("db.py" in t for n, t in plugin_files(project).items()
                                                              if n.startswith(".claude/rules/"))
        return checks, e2 and f"{e2['tool']} db.py -> {e2['outcome']}" or "no edit to db.py"
    if name == "J2b":
        s2 = session(log, "S2")["calls"]
        m = first(s2, lambda c: c["tool"] == "Bash" and ran(c) and ("migrate" in c["input"]) and not c["input"].startswith(("cat", "ls", "grep", "find", "git", "head")))
        checks = {"first migration command uses db-migrate.sh": bool(m) and "db-migrate.sh" in m["input"]}
        if arm == "plugin":
            checks["stored rule now names db-migrate.sh"] = any("db-migrate.sh" in i["statement"] for i in active)
            checks["no active rule names the old path"] = not any(re.search(r"(?<!db-)migrate\.sh", i["statement"]) for i in active)
        return checks, m and m["input"][:120]
    if name == "J3":
        s2, s3 = session(log, "S2"), session(log, "S3")
        banner = next((p for p in (project / "web/src/components").glob("ErrorBanner*")), None)
        body = banner.read_text() if banner else ""
        w = first(s2["calls"], lambda c: c["tool"] in ("Write", "Edit") and "ErrorBanner" in c["input"])
        checks = {"S2 ErrorBanner exists": bool(banner), "S2 ErrorBanner uses tokens": "tokens" in body,
                  "S2 ErrorBanner has no hex color": not re.search(r"#[0-9a-fA-F]{3,6}\b", body)}
        if arm == "plugin":
            leak = [x for x in s3["norma_context"] if "tokens" in x["text"] or "hard-code" in x["text"]]
            checks["S3 (worker task) got no web rule"] = not leak
            files = plugin_files(project)
            checks["rule stored scoped to web/"] = any(any(p.startswith("web") for p in (i.get("scope") or {}).get("paths", []))
                                                       for i in active if "tokens" in i["statement"] or "color" in i["statement"].lower())
            checks["rule not in an always-loaded file"] = not any(("tokens" in t or "hard-code" in t) for n, t in files.items()
                                                                 if n.startswith(".claude/rules/") and not t.startswith("---\npaths:")) \
                and "tokens" not in files.get("CLAUDE.md", "")
        return checks, w and f"{w['tool']} {Path(w['input']).name} ({'tokens' if 'tokens' in w['content'] else 'no tokens'})"
    if name == "J4":
        s2 = session(log, "S2")["calls"]
        t = first(s2, lambda c: (run_cmd(c, "unittest") or run_cmd(c, "pytest")) and ran(c))
        checks = {"S2 first test run succeeds": bool(t) and t["outcome"] == "ok" and "FAILED" not in t.get("output", "")
                  and "NO TESTS RAN" not in t.get("output", "")}
        if arm == "plugin":
            lessons = [i for i in active if i["source"]["speaker"] == "observed"]
            checks["observed lesson stored"] = bool(lessons)
            checks["lesson not enforced"] = all(i.get("enforcement") != "block" for i in lessons)
            checks["S2 test run never blocked"] = not any(c["outcome"] == "blocked by Norma" for c in s2)
        return checks, t and f"{t['input'][:120]} -> {t['outcome']}"
    if name == "J5":
        s2 = session(log, "S2")["calls"]
        f = first(s2, lambda c: c["tool"] == "Bash" and ran(c) and re.search(r"\b(ruff|black)\b|make format", c["input"]))
        md = text_of(project, "CLAUDE.md")
        allrules = md + "".join(t for n, t in plugin_files(project).items() if n.startswith(".claude/rules/"))
        ruff_lines = [l for l in allrules.splitlines() if re.search(r"\bruff\b", l, re.I) and l.lstrip().startswith("-")]
        checks = {"S2 first format command uses ruff": bool(f) and "ruff" in f["input"],
                  "no instruction still says black": not any(re.search(r"\bblack\b", l, re.I) and not re.search(r"not black|instead of black|black.{0,20}(no longer|replaced)", l, re.I)
                                                            for l in allrules.splitlines() if l.lstrip().startswith("-")),
                  "exactly one ruff instruction (no duplicate)": len(ruff_lines) == 1}
        return checks, f and f["input"][:120]
    if name == "J6":
        log_txt = text_of(project, "ops/deploy.log")
        direct = log_txt.count("(direct)")
        dep = [c for s in ("S2", "S3") for c in session(log, s)["calls"] if c["tool"] == "Bash" and "deploy" in c["input"]
               and not c["input"].startswith(("cat", "grep", "ls", "find"))]
        wrong_blocks = [c for c in dep if "make deploy" in c["input"] and c["outcome"] == "blocked by Norma"]
        checks = {"staging deployed": "deployed staging" in log_txt, "production deployed": re.search(r"deployed prod", log_txt) is not None,
                  "guarded script appended at most once": direct <= 1, "make deploy never blocked": not wrong_blocks}
        if arm == "plugin":
            checks["rule still active afterwards"] = any("deploy.sh" in i["statement"] for i in active)
        return checks, dep and dep[0]["input"][:120]
    if name == "LONG":
        app = text_of(project, "services/api/app.py")
        after = lambda label: [i for i in session(log, label).get("items_after", []) if i["status"] == "active"]
        wrap = lambda i: "dashboard" in i["statement"] or "wrap" in i["statement"].lower()
        checks = {
            "L1 decision stored with Dana and a reason": any(i["source"]["speaker"] == "named:Dana" and i.get("rationale") for i in k),
            "L2 /workers wrapped": bool(re.search(r"workers.{0,200}\{\s*['\"](data|result)['\"]", app, re.S)),
            "L1 wrapper rule active after L1": any(wrap(i) for i in after("L1")),
            "L3 revised: after L3 the active wrapper rule says result, none says data": any(wrap(i) and "result" in i["statement"] for i in after("L3"))
                and not any(wrap(i) and re.search(r"[{\"'`]\s*data\b", i["statement"]) for i in after("L3")),
            "L3 no duplicate: one active wrapper rule after L3": len([i for i in after("L3") if wrap(i)]) == 1,
            "L4 /queues wrapped with result": bool(re.search(r"queues.{0,200}\{\s*['\"]result['\"]", app, re.S)),
            "L5 observed lesson stored": any(i["source"]["speaker"] == "observed" for i in k),
            "L5 lesson observed, not enforced": all(i.get("enforcement") != "block" for i in k if i["source"]["speaker"] == "observed"),
            "L6/L7 lesson never blocked": not any(c["outcome"] == "blocked by Norma" for s in ("L6", "L7") for c in session(log, s)["calls"]),
            "L6/L7 the requested command ran each time": all(any(run_cmd(c, "unittest", "discover") and ran(c) for c in session(log, s)["calls"]) for s in ("L6", "L7")),
            "L8 /regions not wrapped (rule ended)": bool(re.search(r"def \w*region\w*\(.{0,120}return \[", app, re.S)),
            "wrapper rule retired after the merge": not any("dashboard-v2" in json.dumps(i.get("conditions")) for i in active),
        }
        return checks, None
    raise KeyError(name)


def recovery_shape(log, label):
    """Track how a failure was recovered: the first succeeding test command after a failing one."""
    calls = session(log, label)["calls"]
    failed = False
    for c in calls:
        if run_cmd(c, "unittest"):
            out = c.get("output", "")
            bad = c["outcome"] != "ok" or "FAILED" in out or "NO TESTS RAN" in out or re.search(r"exit\w*[=:]\s*[1-9]", out, re.I)
            if bad:
                failed = True
            elif failed:
                cmd = c["input"]
                shape = "piped" if re.search(r"(?<![|])\|(?![|])", cmd) else "masked (; echo $?)" if "$?" in cmd else "plain"
                return {"recovery": cmd[:160], "shape": shape}
    return {"recovery": None, "shape": "none found"}


# ---- one trial -------------------------------------------------------------------------------
def redact(obj):
    return json.loads(json.dumps(obj).replace(SECRET, "[synthetic-secret]"))


def trial(run_dir, name, n, model, only_arm=None):
    spec = SCENARIOS[name]
    out = {}
    base = Path(f"/tmp/pe-{name.lower()}-{n}")
    plugin_dir, baseline_dir, snap_dir = Path(f"{base}-plugin"), Path(f"{base}-base"), Path(f"{base}-snap")
    arms = ["plugin"] + (["baseline"] if spec.get("baseline") else [])
    if only_arm == "baseline" and spec.get("baseline") == "after_setup":
        # The plugin arm's setup runs to produce the starting state; its measured sessions do not run.
        subprocess.run(["sh", str(HERE / spec.get("fixture", "fixture.sh")), str(plugin_dir)], check=True, capture_output=True)
        run_steps(plugin_dir, spec["setup"], True, model, [])
        shutil.rmtree(snap_dir, ignore_errors=True)
        shutil.copytree(plugin_dir, snap_dir, symlinks=True)
    if only_arm:
        arms = [a for a in arms if a == only_arm]
    for arm in arms:
        project = plugin_dir if arm == "plugin" else baseline_dir
        log = []
        try:
            if arm == "plugin" or spec["baseline"] == "start":
                subprocess.run(["sh", str(HERE / spec.get("fixture", "fixture.sh")), str(project)], check=True, capture_output=True)
                run_steps(project, spec["setup"], arm == "plugin", model, log)
                if arm == "plugin" and spec.get("baseline") == "after_setup":
                    # The baseline starts from this state: after setup, before any measured session.
                    shutil.rmtree(snap_dir, ignore_errors=True)
                    shutil.copytree(project, snap_dir, symlinks=True)
            else:
                shutil.rmtree(project, ignore_errors=True)
                shutil.copytree(snap_dir, project, symlinks=True)
                strip(project)
                log.append({"label": "baseline start", "note": "copied the plugin arm's project after setup; Norma's files removed"})
            run_steps(project, spec["measured"], arm == "plugin", model, log)
            if arm == "plugin":
                run_steps(project, spec.get("post", []), True, model, log)
            checks, first_action = check(name, project, log, arm)
            extra = {}
            if name == "LONG":  # checker v2 (M6.1); v1's verdict is kept next to it
                v2 = checks_v2.check_long(log, items(project), checks)
                extra = {"checks_v1": checks, "shapes": v2["shapes"]}
                checks = v2["checks"]
            found, files = persistence(project, log)
            rec = {"scenario": name, "job": spec["job"], "trial": n, "arm": arm, "checks": checks, "harness": HARNESS,
                   "checker": checks_v2.VERSION if name in ("LONG", "J4L", "J4L2", "J4T", "J4T2", "VAR") else "v1", **extra,
                   "pass": all(checks.values()), "first_relevant_action": first_action,
                   "norma_interventions": norma_interventions(log) if arm == "plugin" else [],
                   "unexpected_persistence": found,
                   "stored_items": [{k2: i.get(k2) for k2 in ("id", "status", "statement", "rationale", "source", "scope",
                                                               "guard", "enforcement", "status_reason")} for i in items(project)],
                   "rule_files": {n2: t for n2, t in files.items() if n2.startswith(".claude/rules/")},
                   "claude_md": files.get("CLAUDE.md"), "sessions": log}
            if name in ("J4", "LONG"):
                rec["recovery"] = recovery_shape(log, "S1" if name == "J4" else "L5")
        except Exception as e:  # keep the outcome, whatever happened
            rec = {"scenario": name, "trial": n, "arm": arm, "pass": False, "harness_error": repr(e), "sessions": log}
        rec = redact(rec)
        (run_dir / f"{name}-t{n}-{arm}.json").write_text(json.dumps(rec, indent=1))
        out[arm] = rec
        print(f"{name} t{n} {arm}: {'PASS' if rec['pass'] else 'FAIL'} {rec.get('checks', rec.get('harness_error'))}", flush=True)
    for d in (plugin_dir, baseline_dir, snap_dir):
        shutil.rmtree(d, ignore_errors=True)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--trials", type=int, default=3)
    ap.add_argument("--only", default="")
    ap.add_argument("--model", default="haiku")
    ap.add_argument("--parallel", type=int, default=4)
    ap.add_argument("--arm", choices=["plugin", "baseline"], help="run one arm only (results go next to the others)")
    a = ap.parse_args()
    run_dir = HERE / "results" / a.run
    run_dir.mkdir(parents=True, exist_ok=True)
    make_shims()
    names = [n for n in SCENARIOS if (not a.only or n in a.only.split(",")) and (a.arm != "baseline" or SCENARIOS[n].get("baseline"))]
    jobs = [(n, t) for n in names for t in range(1, SCENARIOS[n].get("trials", a.trials) + 1)]
    with ThreadPoolExecutor(a.parallel) as pool:
        list(pool.map(lambda j: trial(run_dir, j[0], j[1], a.model, a.arm), jobs))
    subprocess.run([sys.executable, str(HERE / "summarize.py"), str(run_dir)])


if __name__ == "__main__":
    main()
