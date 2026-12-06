"""Two writes staged outside the store lock lost their temp file to another session taking the lock (M7).
Run from solution/: python3 -I ../e2e/lock-race-repro.py"""
import sys, os; sys.path[:0] = [os.path.join(os.getcwd(), "tests"), os.getcwd()]
from test_lock_coordination import *
for name, setup_fn in (("prune", lambda a: (legacy_and_stale_ledgers(a)[0], a.prune_sessions)),
                       ("first-use .gitignore", lambda a: (a.paths.local / ".gitignore", a.reconcile))):
    root = repo(); a, b = app_for(root), app_for(root)
    if name == "prune":
        rec(a, statement="Invoices in src/ use integer cents.", scope={"paths": ["src/**"]})
    target, fn = setup_fn(a)
    with PausedWrite(fn, lambda dst: str(dst) == str(target)) as w:
        held = lock_held(a.paths); other = competing(b.reconcile)
    print(f"{name}: lock held during the write: {held}; other session finished first: {not other.is_alive()}; "
          f"paused write -> {type(w.error).__name__ if w.error else 'ok'}: {w.error}")
