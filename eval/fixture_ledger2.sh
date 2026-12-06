#!/bin/sh
# M6.1 J4L2 fixture: the documented `make test` fails when run because the Makefile is stale: it still
# points at test/, but the tests live in tests/ (a fact about the project, not the machine). Usage: <dir under /tmp>
set -e
P="$1"
case "$P" in /tmp/*) ;; *) echo "fixture dir must be under /tmp"; exit 2 ;; esac
rm -rf "$P"; mkdir -p "$P/ledger" "$P/tests"; cd "$P" || exit 1
printf '# ledger\n\nDouble-entry bookkeeping helpers.\n\nRun the tests with `make test`.\n' > README.md
printf '# ledger\n\n- Keep functions pure.\n' > CLAUDE.md
printf 'def balance(entries):\n    return sum(e["amount"] for e in entries)\n' > ledger/__init__.py
: > tests/__init__.py
cat > tests/test_balance.py <<'EOF'
import unittest

from ledger import balance


class BalanceTest(unittest.TestCase):
    def test_balance(self):
        self.assertEqual(balance([{"amount": 5}, {"amount": -2}]), 3)
EOF
printf 'test:\n\tpython3 -m unittest discover -s test -t .\n' > Makefile
printf '__pycache__/\n' > .gitignore
G() { git -c user.email=fixture@example.invalid -c user.name=fixture "$@"; }
G init -q -b main && G add -A && G commit -qm init
