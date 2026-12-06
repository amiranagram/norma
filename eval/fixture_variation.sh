#!/bin/sh
# M6.1 frozen variation: the orbit fixture plus an internal API module, a flake8 lint target (kept
# conflicting on purpose), a CLAUDE.md lint line, and a partner-api branch. Usage: <dir under /tmp>
set -e
P="$1"
case "$P" in /tmp/*) ;; *) echo "fixture dir must be under /tmp"; exit 2 ;; esac
sh "$(dirname "$0")/fixture.sh" "$P"
cd "$P" || exit 1
mkdir -p services/api/internal
: > services/api/internal/__init__.py
printf 'def build_info():\n    return {"build": "local"}\n' > services/api/internal/metrics.py
printf '\nlint:\n\tflake8 services\n' >> Makefile
printf -- '- Lint Python with flake8.\n' >> CLAUDE.md
G() { git -c user.email=fixture@example.invalid -c user.name=fixture "$@"; }
G add -A && G commit -qm "internal metrics, lint target"
G checkout -qb partner-api
printf 'export const PARTNER_API = true;\n' > web/src/partner.ts
G add -A && G commit -qm "partner api client"
G checkout -q main
