import json
import tempfile
import unittest
from pathlib import Path

from precedent import projector
from precedent.items import apply_record, validate_record
from precedent.secrets import SecretGuard
from precedent.store import (Paths, SecretRejected, StoreCorrupt, load_knowledge, locked, persist, repair,
                             save_knowledge)

TODAY, NOW = "2026-12-06", "2026-12-06T10:00:00Z"


def project(env=""):
    root = Path(tempfile.mkdtemp())
    if env:
        (root / ".env").write_text(env)
    return root, Paths(root), SecretGuard(root, environ={})


def items_with(*records):
    items = []
    for r in records:
        base = {"kind": "decision", "rationale": None}
        base.update(r)
        _, items = apply_record(validate_record(dict(base, resolution={"new": True})), items, TODAY, NOW, None)
    return items


class Persistence(unittest.TestCase):
    def test_rejected_content_leaves_no_trace_on_disk(self):
        root, paths, guard = project("DB_PASS=tulip-garden\n")
        target = root / ".precedent" / "local" / "x.json"
        with self.assertRaises(SecretRejected) as cm:
            persist(target, "value tulip-garden", guard)
        self.assertNotIn("tulip", str(cm.exception))
        self.assertFalse((root / ".precedent").exists())  # not even the directory was created

    def test_atomic_write_and_backup(self):
        root, paths, guard = project()
        save_knowledge(paths, {"version": 1, "items": items_with({"statement": "Use pnpm for package scripts"})}, guard)
        first = paths.knowledge.read_text()
        save_knowledge(paths, {"version": 1, "items": []}, guard)
        self.assertEqual(paths.backup.read_text(), first)
        self.assertEqual(list(paths.dir.glob(".*tmp*")), [])

    def test_secret_in_store_is_rejected_before_backup(self):
        root, paths, guard = project("API=tulip-garden\n")
        save_knowledge(paths, {"version": 1, "items": []}, guard)
        data = {"version": 1, "items": [{"id": "k-1", "status": "active", "statement": "tulip-garden"}]}
        with self.assertRaises(SecretRejected):
            save_knowledge(paths, data, guard)
        self.assertFalse(paths.backup.exists())
        self.assertNotIn("tulip", paths.knowledge.read_text())

    def test_corrupt_store_is_reported_and_repairable(self):
        root, paths, guard = project()
        save_knowledge(paths, {"version": 1, "items": []}, guard)
        save_knowledge(paths, {"version": 1, "items": items_with({"statement": "Use pnpm for package scripts"})}, guard)
        paths.knowledge.write_text("{ broken")
        with self.assertRaises(StoreCorrupt):
            load_knowledge(paths)
        self.assertIn("restored", repair(paths, guard))
        self.assertEqual(load_knowledge(paths)["items"], [])

    def test_lock_creates_ignored_local_dir_and_cleans_stale_temp(self):
        root, paths, guard = project()
        paths.dir.mkdir()
        stale = paths.dir / ".knowledge.json.tmp-999"
        stale.write_text("half")
        with locked(paths, guard):
            pass
        self.assertFalse(stale.exists())
        self.assertEqual((paths.local / ".gitignore").read_text().splitlines()[-1], "*")


class Projections(unittest.TestCase):
    def test_global_and_path_scoped_files(self):
        items = items_with({"statement": "Use pnpm for package scripts", "rationale": "CI only has pnpm"},
                           {"statement": "Validate request bodies with zod", "scope": {"paths": ["src/api/**"]}},
                           {"statement": "Tag releases with make ship", "scope": {"tasks": {"triggers": ["release"]}}})
        files = projector.render(items)
        self.assertEqual(len(files), 2)
        g = files["global.md"]
        self.assertIn("- Use pnpm for package scripts Why: CI only has pnpm. _(user, 2026-12-06; k-", g)
        api = [v for k, v in files.items() if k != "global.md"][0]
        self.assertTrue(api.startswith('---\npaths:\n  - "src/api/**"\n---\n'))
        self.assertNotIn("make ship", g + api)  # task-scoped knowledge is injected, never projected

    def test_retired_items_disappear(self):
        root, paths, guard = project()
        items = items_with({"statement": "Use pnpm for package scripts"})
        projector.reconcile(paths, items, guard)
        self.assertTrue((paths.rules / "global.md").exists())
        items[0]["status"] = "retired"
        report = projector.reconcile(paths, items, guard)
        self.assertEqual(report["removed"], ["global.md"])

    def test_hand_edits_are_detected_and_kept(self):
        root, paths, guard = project()
        items = items_with({"statement": "Use pnpm for package scripts"})
        projector.reconcile(paths, items, guard)
        f = paths.rules / "global.md"
        f.write_text(f.read_text() + "- my own note\n")
        items += items_with({"statement": "Write commit messages in imperative mood"})
        report = projector.reconcile(paths, items, guard)
        self.assertEqual(report["conflicts"], ["global.md"])
        self.assertIn("my own note", f.read_text())
        report = projector.reconcile(paths, items, guard, force=True)
        self.assertEqual(report["written"], ["global.md"])

    def test_foreign_files_are_left_alone(self):
        root, paths, guard = project()
        paths.rules.mkdir(parents=True)
        (paths.rules / "notes.md").write_text("mine")
        projector.reconcile(paths, [], guard)
        self.assertEqual((paths.rules / "notes.md").read_text(), "mine")

    def test_exception_rendered_under_parent(self):
        items = items_with({"statement": "Use pnpm for package scripts"})
        _, items = apply_record(validate_record({"kind": "decision", "statement": "Use npm inside the legacy app",
                                                 "scope": {"paths": ["legacy/**"]}, "resolution": {"narrows": items[0]["id"]}}),
                                items, TODAY, NOW, None)
        g = projector.render(items)["global.md"]
        self.assertIn("  - Exception in `legacy/**`: Use npm inside the legacy app", g)


if __name__ == "__main__":
    unittest.main()
