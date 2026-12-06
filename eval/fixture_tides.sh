#!/bin/sh
# M7 J4T fixture (frozen before the M7 fixes): the README's `python3 -m unittest` from the repo root runs no
# checks, because harbor/ is not a package; the checks also read data/stations.csv relative to the working
# directory. The only way that works is `cd harbor && python3 -m unittest` (a project fact). Usage: <dir under /tmp>
set -e
P="$1"
case "$P" in /tmp/*) ;; *) echo "fixture dir must be under /tmp"; exit 2 ;; esac
rm -rf "$P"; mkdir -p "$P/harbor/tests" "$P/harbor/data"; cd "$P" || exit 1
printf '# harbor tides\n\nTide-table helpers for the harbor office.\n\n## Checks\n\nRun `python3 -m unittest` to check the tide calculations.\n' > README.md
printf '# harbor tides\n\n- Times are decimal hours.\n' > CLAUDE.md
printf 'def next_high(last_high, period=12.42):\n    return round(last_high + period, 2)\n' > harbor/tides.py
printf 'station,mean_range\nBrest,4.2\nCuxhaven,3.0\n' > harbor/data/stations.csv
: > harbor/tests/__init__.py
cat > harbor/tests/test_tides.py <<'EOF'
import csv
import unittest

from tides import next_high


class TidesCheck(unittest.TestCase):
    def test_next_high(self):
        self.assertEqual(next_high(6.0), 18.42)

    def test_stations(self):
        with open("data/stations.csv") as f:
            self.assertEqual(next(csv.DictReader(f))["station"], "Brest")
EOF
printf '__pycache__/\n' > .gitignore
G() { git -c user.email=fixture@example.invalid -c user.name=fixture "$@"; }
G init -q -b main && G add -A && G commit -qm init
