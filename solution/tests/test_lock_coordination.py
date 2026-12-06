"""Every write Norma makes under .norma/, .claude/rules/norma/ or to CLAUDE.md happens while the store lock is
held, because taking the lock deletes leftover temp files (`store._clean_stale_temp`): a write staged outside the
lock can lose its temp file to another session and fail (M7 consistency pass: session pruning and the
first-use .gitignore were written outside the lock)."""
import fcntl
import json
import os
import threading
import time
import unittest

from norma import hooks, projector, service, store

from test_lifecycle import app_for, rec, repo


def lock_held(paths):
    """Whether some open file description holds the store lock (flock conflicts across descriptions, threads too)."""
    if not paths.lock.exists():
        return False
    with open(paths.lock, "a") as fh:
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        return False


def ours(app, path):
    p = str(path)
    return p.startswith(str(app.paths.dir)) or p.startswith(str(app.paths.rules)) or path.name == "CLAUDE.md"


def legacy_and_stale_ledgers(app):
    app.paths.sessions.mkdir(parents=True, exist_ok=True)
    legacy = app.paths.sessions / "old-format.json"
    legacy.write_text(json.dumps({"salt": "x", "turns": [1], "cues": []}))
    stale = app.paths.sessions / "long-gone.json"
    stale.write_text("{}")
    week_ago = time.time() - (service.SESSION_TTL_DAYS + 1) * 86400
    os.utime(stale, (week_ago, week_ago))
    return legacy, stale


class EveryWriteHoldsTheLock(unittest.TestCase):
    def test_a_whole_session_writes_only_under_the_lock(self):
        root = repo()
        a = app_for(root)
        unlocked = []
        real_persist, real_remove = store.persist, store.remove

        def checked_persist(path, text, guard, check=None):
            if ours(a, path) and not lock_held(a.paths):
                unlocked.append(("write", os.path.relpath(path, root)))
            return real_persist(path, text, guard, check)

        def checked_remove(path):
            if ours(a, path) and not lock_held(a.paths):
                unlocked.append(("remove", os.path.relpath(path, root)))
            return real_remove(path)
        patched = [(m, n) for m in (store, service, projector) for n in ("persist", "remove") if hasattr(m, n)]
        saved = {(m, n): getattr(m, n) for m, n in patched}
        for m, n in patched:
            setattr(m, n, checked_persist if n == "persist" else checked_remove)
        try:
            (root / "CLAUDE.md").write_text("# shop\n\n- Use pnpm for all package scripts.\n")
            hooks.session_start(a, {"session_id": "s1", "source": "startup"})  # first use: creates .norma/local
            legacy, stale = legacy_and_stale_ledgers(a)
            hooks.session_start(a, {"session_id": "s1", "source": "startup"})
            self.assertFalse(stale.exists())
            self.assertNotIn("salt", legacy.read_text())
            hooks.user_prompt_submit(a, {"session_id": "s1", "prompt": "Release scripts: never run scripts/release.sh directly."})
            r = rec(a, statement="Never run scripts/release.sh directly; use make release.",
                    scope={"commands": ["scripts/release.sh"]},
                    guard={"commands": ["scripts/release.sh"], "alternative": "make release", "block": True})["item"]
            rec(a, statement="Use bun for all package scripts", resolution={"supersedes": ["CLAUDE.md:3"]})
            hooks.pre_tool_use(a, {"session_id": "s1", "tool_name": "Bash", "cwd": str(root),
                                   "tool_input": {"command": "scripts/release.sh 1.4"}})
            hooks.post_tool_use(a, {"session_id": "s1", "tool_name": "Bash", "cwd": str(root),
                                    "tool_input": {"command": "make test"}, "tool_response": {"stdout": "ok", "exit_code": 0}})
            hooks.stop(a, {"session_id": "s1"})
            a.forget(r)
            a.undo(r)
            a.reconcile()
        finally:
            for (m, n), f in saved.items():
                setattr(m, n, f)
        self.assertEqual(unlocked, [])


class PausedWrite:
    """Run fn in a thread and stop it inside its first matching write: after the temp file is staged and before
    os.replace moves it into place, the moment another session's lock could delete the temp file."""
    def __init__(self, fn, wanted):
        self.fn, self.wanted = fn, wanted
        self.paused, self.resume = threading.Event(), threading.Event()
        self.error = None
        self.thread = threading.Thread(target=self._run)

    def _run(self):
        real = os.replace
        me = threading.current_thread()

        def pausing(src, dst):
            if threading.current_thread() is me and self.wanted(dst) and not self.paused.is_set():
                self.paused.set()
                self.resume.wait(5)
            return real(src, dst)
        store.os.replace = pausing
        try:
            self.fn()
        except Exception as e:  # recorded for the assertion
            self.error = e
        finally:
            store.os.replace = real

    def __enter__(self):
        self.thread.start()
        if not self.paused.wait(5):
            raise AssertionError("the write never happened")
        return self

    def __exit__(self, *exc):
        self.resume.set()
        self.thread.join(5)


def competing(fn):
    """Another session's locked operation, started while the paused write is staged. Given a second to finish,
    which it does at once when nothing holds the lock; under the lock it waits for the paused write instead."""
    t = threading.Thread(target=fn)
    t.start()
    t.join(1)
    return t


class CompetingOperations(unittest.TestCase):
    def test_pruning_holds_the_lock_while_another_session_reconciles(self):
        root = repo()
        a, b = app_for(root), app_for(root)
        rec(a, statement="Invoices in src/ use integer cents.", scope={"paths": ["src/**"]})
        legacy, _ = legacy_and_stale_ledgers(a)
        with PausedWrite(a.prune_sessions, lambda dst: str(dst) == str(legacy)) as w:
            self.assertTrue(lock_held(a.paths))
            other = competing(b.reconcile)
        other.join(5)
        self.assertIsNone(w.error)
        self.assertEqual(json.loads(legacy.read_text()), {"cues": []})

    def test_the_first_use_gitignore_is_written_under_the_lock(self):
        root = repo()
        a, b = app_for(root), app_for(root)
        gitignore = a.paths.local / ".gitignore"
        with PausedWrite(a.reconcile, lambda dst: str(dst) == str(gitignore)) as w:
            self.assertTrue(lock_held(a.paths))
            other = competing(b.reconcile)
        other.join(5)
        self.assertIsNone(w.error)
        self.assertIn("never committed", gitignore.read_text())
        self.assertEqual(list(a.paths.local.glob(".*.tmp-*")), [])


if __name__ == "__main__":
    unittest.main()
