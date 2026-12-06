"""Replacement vs exception: an exception needs the user's own words (M6.1 final2 LONG t3)."""
import json
import tempfile
import unittest
from pathlib import Path

from norma import intent
from norma.secrets import SecretGuard
from norma.service import Norma

from test_lifecycle import DAY, Clock, git, repo

WRAP = {"kind": "constraint", "statement": "Every API endpoint returns its payload wrapped as {\"data\": ...}.",
        "speaker": "named:Dana", "scope": {"paths": ["services/api/**"]},
        "conditions": [{"type": "branch_merged", "branch": "dashboard-v2"}]}
REVISED = {"kind": "decision", "statement": "Use the wrapper key \"result\" instead of \"data\" in API endpoint responses.",
           "speaker": "named:Dana", "scope": {"paths": ["services/api/**"]}}


def say(app, text):
    """A typed user turn, as Claude Code writes it to the session transcript, then the hook's note."""
    path = app.root / ".transcript.jsonl"
    n = sum(1 for _ in open(path)) if path.exists() else 0
    with open(path, "a") as f:
        f.write(json.dumps({"type": "user", "promptId": f"p{n}", "message": {"role": "user", "content": text}}) + "\n")
    app.note_transcript(str(path))


def project():
    root = repo()
    (root / "services" / "api" / "internal").mkdir(parents=True)
    (root / "services" / "api" / "app.py").write_text("ROUTES = {}\n")
    git(root, "add", "-A"); git(root, "commit", "-qm", "api")
    git(root, "checkout", "-qb", "dashboard-v2"); git(root, "commit", "-q", "--allow-empty", "-m", "v2")
    git(root, "checkout", "-q", "main")
    return root


class Fixture(unittest.TestCase):
    def setUp(self):
        self.root = project()
        self.app = Norma(self.root, guard=SecretGuard(self.root, environ={}), now=Clock(DAY), session_id="s1")
        say(self.app, "Every API endpoint returns its payload wrapped as data until dashboard-v2 is merged; Dana decided.")
        self.parent = self.rec(WRAP)["item"]
        say(self.app, "One exception: endpoints under services/api/internal/ return bare payloads.")
        self.internal = self.rec({"kind": "constraint", "statement": "Endpoints under services/api/internal/ return bare payloads.",
                                  "speaker": "user", "scope": {"paths": ["services/api/internal/**"]},
                                  "resolution": {"narrows": self.parent}})
        self.assertEqual(self.internal["result"], "recorded", self.internal)

    def rec(self, record, **extra):
        return self.app.record(json.dumps(dict(record, **extra)))

    def items(self):
        return {i["id"]: i for i in json.loads(self.app.paths.knowledge.read_text())["items"]}

    def active(self):
        return [i for i in self.items().values() if i["status"] == "active"]


class Replacement(Fixture):
    def test_the_failing_case_replays_and_ends_as_a_replacement(self):
        # LONG final2 t3: the user turn limits nothing; Claude tried narrows (same scope), then narrows on app.py.
        say(self.app, 'Change of plan from Dana: the wrapper key is "result", not "data", until dashboard-v2 is merged. '
                           "Update the existing endpoints to match.")
        first = self.rec(REVISED)
        self.assertEqual(first["result"], "needs_decision")
        same = self.rec(REVISED, resolution={"narrows": self.parent})
        self.assertEqual(same["result"], "rejected")
        smaller = self.rec(dict(REVISED, scope={"paths": ["services/api/app.py"]}), resolution={"narrows": self.parent})
        self.assertEqual(smaller["result"], "rejected")
        self.assertIn("supersedes", smaller["reason"])
        self.assertIn("ask", smaller["reason"])
        self.assertEqual(len([i for i in self.active() if "wrap" in i["statement"].lower() or "wrapper" in i["statement"]]), 1)
        done = self.rec(REVISED, resolution={"supersedes": [self.parent]})
        self.assertEqual(done["result"], "recorded")
        items = self.items()
        new = items[done["item"]]
        self.assertEqual(items[self.parent]["status"], "retired")
        self.assertEqual(new["source"]["speaker"], "named:Dana")
        self.assertEqual(new["conditions"][0]["branch"], "dashboard-v2")  # the end survives
        self.assertTrue(new["scope"]["paths"] == ["services/api/**"])     # a sibling endpoint is covered too
        self.assertEqual(items[self.internal["item"]]["narrows"], new["id"])
        self.assertEqual(items[self.internal["item"]]["status"], "active")

    def test_working_in_one_file_does_not_make_a_revision_an_exception(self):
        say(self.app, "While you're in services/api/app.py: Dana changed it, the wrapper key is now result everywhere.")
        self.assertEqual(self.rec(REVISED)["result"], "needs_decision")
        r = self.rec(dict(REVISED, scope={"paths": ["services/api/app.py"]}), resolution={"narrows": self.parent})
        self.assertEqual(r["result"], "rejected")


class GenuineException(Fixture):
    def test_the_user_limits_it_to_one_file_in_the_original_turn(self):
        say(self.app, 'Only in services/api/app.py, use the wrapper key "result" instead of "data"; leave the rest alone.')
        self.assertEqual(self.rec(REVISED)["result"], "needs_decision")
        r = self.rec(dict(REVISED, scope={"paths": ["services/api/app.py"]}), resolution={"narrows": self.parent})
        self.assertEqual(r["result"], "recorded", r)
        items = self.items()
        self.assertEqual(items[self.parent]["status"], "active")  # elsewhere the parent still applies
        self.assertEqual(items[r["item"]]["narrows"], self.parent)

    def test_a_later_clarification_establishes_it(self):
        say(self.app, 'Dana says use "result" instead of "data".')
        self.assertEqual(self.rec(REVISED)["result"], "needs_decision")
        say(self.app, "Just for app.py, the other files keep data.")
        r = self.rec(dict(REVISED, scope={"paths": ["services/api/app.py"]}), resolution={"narrows": self.parent})
        self.assertEqual(r["result"], "recorded", r)

    def test_an_audience_named_by_the_user(self):
        say(self.app, 'For the mobile client only, the wrapper key is "result".')
        r = self.rec(dict(REVISED, scope={"paths": ["services/api/**"], "tasks": {"triggers": ["mobile client"]}}),
                     resolution={"narrows": self.parent})
        self.assertEqual(r["result"], "recorded", r)


class GlobScopes(unittest.TestCase):
    """M8 installation run: "The README in migrations/legacy/ is the exception" was refused twice because Claude
    scoped the exception as migrations/legacy/README*, and a segment with a glob character gave no words at all."""
    SAID = ["Heads-up for this repo: migrations/legacy/ is frozen until the migration branch is merged. The README "
            "in migrations/legacy/ is the exception; it can still be edited."]
    PARENT = {"paths": ["migrations/legacy/**"]}

    def test_a_glob_segment_still_names_its_words(self):
        for exc in ("migrations/legacy/README*", "migrations/legacy/README.md", "migrations/legacy/{README,NOTES}.md"):
            self.assertTrue(intent.supported(self.SAID, {"paths": [exc]}, self.PARENT), exc)
        self.assertEqual(intent.scope_words({"paths": ["src/**/*.sql"]}), {"src", "sql"})

    def test_a_glob_alone_still_proves_nothing(self):
        self.assertFalse(intent.supported(self.SAID, {"paths": ["migrations/legacy/*.sql"]}, self.PARENT))
        self.assertFalse(intent.supported(["Use the new endpoints everywhere."], {"paths": ["migrations/legacy/README*"]}, self.PARENT))


class CommandException(unittest.TestCase):
    def test_a_dry_run_exception_stated_in_ordinary_language(self):
        # Directed guard test on 889fcd1: "Dry runs are fine: scripts/stamp.sh --dry-run may always be run
        # directly. Remember that exception." was refused (command scopes and the whole turn were not seen).
        root = repo()
        app = Norma(root, guard=SecretGuard(root, environ={}), now=Clock(DAY), session_id="s1")
        say(app, "From now on, never run scripts/release.sh directly: release with make release.")
        parent = app.record(json.dumps({"kind": "constraint", "statement": "Never run scripts/release.sh directly; use make release.",
                                        "speaker": "user", "scope": {"commands": ["scripts/release.sh"]}}))["item"]
        for turn in ("Dry runs are fine: scripts/release.sh --dry-run may always be run directly. Remember that exception.",
                     "Dry runs are fine: scripts/release.sh --dry-run may always be run directly."):
            with self.subTest(turn=turn):
                say(app, turn)
                r = app.record(json.dumps({"kind": "convention", "statement": "Running scripts/release.sh --dry-run directly is allowed.",
                                           "speaker": "user", "scope": {"commands": ["scripts/release.sh --dry-run"]},
                                           "resolution": {"narrows": parent}}))
                self.assertIn(r["result"], ("recorded", "duplicate"), r)


class Ambiguity(Fixture):
    def test_unclear_intent_changes_nothing_and_asks_one_question(self):
        say(self.app, 'Dana mentioned "result" for the wrapper key.')
        self.assertIn("ask", self.rec(REVISED)["message"])
        before = sorted(i["id"] for i in self.active())
        r = self.rec(dict(REVISED, scope={"paths": ["services/api/app.py"]}), resolution={"narrows": self.parent})
        self.assertEqual(r["result"], "rejected")
        self.assertEqual(sorted(i["id"] for i in self.active()), before)


class NothingRawIsKept(Fixture):
    def ledger(self):
        return "".join(p.read_text() for p in self.app.paths.sessions.glob("*.json"))

    def test_turns_leave_no_words_or_fingerprints(self):
        say(self.app, "Only in services/api/app.py, use result. Secretly-named-thing stays.")
        say(self.app, "Please tidy the README and fix the typo in the intro.")
        text = self.ledger()
        for word in ("services/api/app.py", "app.py", "Secretly", "result", "README", "typo"):
            self.assertNotIn(word, text)
        ledger = json.loads(next(self.app.paths.sessions.glob("*.json")).read_text())
        self.assertNotIn("turns", ledger)
        self.assertNotIn("salt", ledger)

    def test_a_pending_decision_keeps_only_a_prompt_id(self):
        say(self.app, 'Dana says use "result" instead of "data".')
        self.assertEqual(self.rec(REVISED)["result"], "needs_decision")
        ledger = json.loads(next(self.app.paths.sessions.glob("*.json")).read_text())
        self.assertEqual(ledger["pending"][self.parent], {"since": "p2"})

    def test_held_turns_are_not_evidence(self):
        say(self.app, 'Dana says use "result" instead of "data".')
        self.assertEqual(self.rec(REVISED)["result"], "needs_decision")
        for held in ("Only in services/api/app.py. Don't remember this.",
                     "Only in services/api/app.py. No file writes, just answer."):
            with self.subTest(held=held):
                say(self.app, held)
                r = self.rec(dict(REVISED, scope={"paths": ["services/api/app.py"]}), resolution={"narrows": self.parent})
                self.assertEqual(r["result"], "rejected", r)


class ThroughTheHook(unittest.TestCase):
    def test_ordinary_prompts_leave_no_words_and_held_prompts_write_nothing(self):
        from norma import hooks
        root = project()
        app = Norma(root, guard=SecretGuard(root, environ={}), now=Clock(DAY), session_id="s1")
        tr = root / ".transcript.jsonl"
        tr.write_text("")
        hooks.user_prompt_submit(app, {"prompt": "Rename the helper in billing/totals.py and explain the diff.",
                                       "transcript_path": str(tr), "prompt_id": "p0"})
        ledgers = list(app.paths.sessions.glob("*.json"))
        before = {q: q.read_bytes() for q in ledgers}
        for word in ("helper", "billing", "totals", "diff"):
            self.assertFalse(any(word in b.decode() for b in before.values()), word)
        for held in ("Only in totals.py, use cents. Don't remember this.", "Only in totals.py. No file writes, please."):
            hooks.user_prompt_submit(app, {"prompt": held, "transcript_path": str(tr), "prompt_id": "p1"})
            self.assertEqual({q: q.read_bytes() for q in app.paths.sessions.glob("*.json")}, before, held)


class UpgradeFromWordHashes(unittest.TestCase):
    """Ledgers written by 889fcd1..cda1c87 hold `salt`, `turn` and `turns` (per-turn word hashes)."""
    def setUp(self):
        from norma import hooks
        self.hooks = hooks
        self.root = project()
        self.app = Norma(self.root, guard=SecretGuard(self.root, environ={}), now=Clock(DAY), session_id="s1")
        self.tr = self.root / ".transcript.jsonl"
        self.tr.write_text("")
        self.app.paths.sessions.mkdir(parents=True, exist_ok=True)
        self.old = {"salt": "a1b2c3d4e5f60718", "turn": 2, "loaded": [],
                    "turns": [{"limited": True, "h": ["0123456789abcdef", "fedcba9876543210"], "n": 2}]}
        self.ledger = self.app.paths.sessions / "s1.json"
        self.ledger.write_text(json.dumps(self.old))
        self.other = self.app.paths.sessions / "older-session.json"
        self.other.write_text(json.dumps(self.old))

    def test_an_ordinary_prompt_removes_the_old_fields(self):
        self.hooks.user_prompt_submit(self.app, {"prompt": "Tidy the README intro.", "transcript_path": str(self.tr), "prompt_id": "p0"})
        ledger = json.loads(self.ledger.read_text())
        for key in ("salt", "turn", "turns"):
            self.assertNotIn(key, ledger)

    def test_session_start_cleans_every_old_ledger(self):
        self.hooks.session_start(self.app, {"session_id": "s1", "source": "startup"})
        for path in (self.ledger, self.other):
            self.assertFalse({"salt", "turn", "turns"} & set(json.loads(path.read_text())), path)

    def test_a_no_file_writes_request_leaves_the_ledger_untouched(self):
        before = self.ledger.read_bytes()
        self.hooks.user_prompt_submit(self.app, {"prompt": "No file writes, just tell me what the release script does.",
                                                 "transcript_path": str(self.tr), "prompt_id": "p0"})
        self.assertEqual(self.ledger.read_bytes(), before)


class Words(unittest.TestCase):
    def test_limiting_language(self):
        self.assertTrue(intent.limits("Only in app.py, use result."))
        self.assertTrue(intent.limits("Everything except the internal endpoints."))
        self.assertFalse(intent.limits("Change of plan from Dana: the key is result, not data. Update the existing endpoints."))


if __name__ == "__main__":
    unittest.main()
