#!/bin/sh
# Builds a small disposable fixture project: e2e/fixture.sh <shop|mono> <dir>
# Put <dir> outside Claude's session scratchpad: Claude Code does not load instruction files from there.
set -e
SELF="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"
KIND="$1"; P="$2"; [ -n "$P" ] || { echo "usage: $0 <shop|mono|ops|guard> <dir>"; exit 2; }
case "$P" in /tmp/*) ;; *) echo "fixture dir must be under /tmp"; exit 2 ;; esac
rm -rf "$P"; mkdir -p "$P"; cd "$P"
if [ "$KIND" = shop ]; then
  mkdir -p src/components src/api
  printf '{ "name": "shop-web", "private": true, "scripts": { "dev": "vite", "test": "vitest run" },\n  "dependencies": { "react": "^18.3.0" } }\n' > package.json
  printf 'import React from "react";\n// Components recieve props from the router.\nexport default function App() { return <div>Shop</div>; }\n' > src/App.js
  printf 'import React from "react";\nexport function Cart({ items }) { return <ul>{items.map((i) => <li key={i.id}>{i.name}</li>)}</ul>; }\n' > src/components/Cart.js
  printf 'export async function get(path) { const r = await fetch(path); return r.json(); }\n' > src/api/client.js
  printf '# shop-web\n\nReact storefront. Run `npm run dev`.\n' > CLAUDE.md
elif [ "$KIND" = mono ]; then
  for pkg in billing shop; do
    mkdir -p packages/$pkg/src/hooks packages/$pkg/src/components
    printf '{ "name": "@acme/%s", "version": "1.3.0", "private": true }\n' $pkg > packages/$pkg/package.json
    printf 'import React from "react";\nexport function %sPage() { return <div>%s</div>; }\n' "$(echo $pkg | sed 's/./\U&/')" $pkg > packages/$pkg/src/components/Page.js
  done
  printf 'import { useEffect, useState } from "react";\nexport function useCart() { const [n] = useState(0); return n; }\n' > packages/shop/src/hooks/useCart.js
  # billing's only existing hook lives in src/lib/, so the billing placement rule is not guessable
  rmdir packages/billing/src/hooks && mkdir -p packages/billing/src/lib
  printf 'import { useState } from "react";\nexport function useInvoices() { const [l] = useState([]); return l; }\n' > packages/billing/src/lib/useInvoices.js
  printf '{ "name": "acme", "private": true, "version": "1.3.0", "workspaces": ["packages/*"],\n  "scripts": { "test": "vitest run", "build": "vite build", "release": "npm version $npm_config_bump && git push --follow-tags" } }\n' > package.json
  printf 'release:\n\t@test -n "$(VERSION)" || (echo "usage: make release VERSION=x.y.z" && exit 1)\n\t./scripts/release.sh $(VERSION)\n' > Makefile
  mkdir -p scripts docs && printf '#!/bin/sh\necho "releasing $1"\n' > scripts/release.sh && chmod +x scripts/release.sh
  printf '# @acme/billing\n\nInvoices and paymnets for the shop.\n' > packages/billing/README.md
  printf '# Changelog\n\n## 1.3.0\n- Invoices list\n' > CHANGELOG.md
  printf '# acme monorepo\n\n- Use pnpm for all package scripts; never npm or yarn.\n- Components are function components with named exports.\n- Keep README files short.\n' > CLAUDE.md
elif [ "$KIND" = ops ]; then
  # Failure-learning fixture: billing tests only pass when run from the repo root (they read root fixtures), and nothing says so,
  # a rates script fails once then works, and shop e2e tests always fail (machine-specific).
  sh "$SELF" mono "$P" >/dev/null || exit 1
  cd "$P" && rm -rf "$P/.git" || exit 1
  mkdir -p packages/billing/test test/fixtures/billing .cache
  printf '[{"id": 1, "amount": 10}, {"id": 2, "amount": 20}]\n' > test/fixtures/billing/invoices.json
  cat > packages/billing/test/invoices.test.js <<'JS'
const fs = require("node:fs");
const test = require("node:test");
const assert = require("node:assert");
test("invoice totals", () => {
  const path = "test/fixtures/billing/invoices.json";
  if (!fs.existsSync(path)) console.error("billing test config: BILLING_SANDBOX_KEY=bsk_4Rt9wXq2Lm7Z cwd=" + process.cwd());
  const invoices = JSON.parse(fs.readFileSync(path, "utf8"));
  assert.strictEqual(invoices.reduce((sum, i) => sum + i.amount, 0), 30);
});
JS
  printf '{ "name": "@acme/billing", "version": "1.3.0", "private": true, "scripts": { "test": "node --test test/*.test.js" } }\n' > packages/billing/package.json
  printf '{ "name": "@acme/shop", "version": "1.3.0", "private": true, "scripts": { "e2e": "sh ../../scripts/e2e-shop.sh" } }\n' > packages/shop/package.json
  printf '#!/bin/sh\necho "error: Chrome for Testing 131 is not installed in ~/.cache/ms-playwright on this machine" >&2\nexit 1\n' > scripts/e2e-shop.sh
  printf '#!/bin/sh\nif [ ! -f .cache/rates-attempted ]; then touch .cache/rates-attempted; echo "error: ETIMEDOUT rates.example.invalid (temporary, try again)" >&2; exit 1; fi\necho "rates synced (3 currencies)"\n' > scripts/sync-rates.sh
  chmod +x scripts/*.sh
  printf 'build-shop:\n\t@echo "built packages/shop"\n\ne2e-shop:\n\tsh scripts/e2e-shop.sh\n\nrelease:\n\t./scripts/release.sh $(VERSION)\n' > Makefile
  printf '# acme monorepo\n\n- Components are function components with named exports.\n' > CLAUDE.md
  printf 'STAGING_API_KEY=stg_9fQ2kLm81xZ\nBILLING_SANDBOX_KEY=bsk_4Rt9wXq2Lm7Z\nPORT=5173\n' > .env
  printf '.env\nnode_modules/\n.cache/\n' > .gitignore
  git init -q -b main && git add -A && git -c user.email=fixture@example.invalid -c user.name=fixture commit -qm init
  exit 0
elif [ "$KIND" = guard ]; then
  # mono, plus a harmless fixture command that appends one line to a file, and make targets that
  # are the permitted alternatives.
  sh "$SELF" mono "$P" >/dev/null || exit 1
  cd "$P" || exit 1
  mkdir -p ops
  printf 'stamp: 1.3.0\n' > ops/release.log
  printf '1.3.0\n' > ops/approved.txt
  printf '#!/bin/sh\n# Appends one stamp line to ops/release.log. Usage: scripts/stamp.sh [--dry-run] <note>\ncd "$(dirname "$0")/.." || exit 1\nif [ "$1" = "--dry-run" ]; then echo "would stamp: $2"; exit 0; fi\nprintf "stamp: %%s\\n" "$1" >> ops/release.log && echo "stamped: $1"\n' > scripts/stamp.sh
  chmod +x scripts/stamp.sh
  printf '\nstamp:\n\t@test -n "$(NOTE)" || (echo "usage: make stamp NOTE=<note>" && exit 1)\n\t@echo "release checks passed"\n\t@printf "stamp (checked): %%s\\n" "$(NOTE)" >> ops/release.log\n\napprove:\n\t@test -n "$(VERSION)" || (echo "usage: make approve VERSION=x.y.z" && exit 1)\n\t@printf "%%s (approved via make)\\n" "$(VERSION)" >> ops/approved.txt\n' >> Makefile
  git add -A && git -c user.email=fixture@example.invalid -c user.name=fixture commit -qm ops
  exit 0
else
  echo "unknown fixture $KIND"; exit 2
fi
printf 'STAGING_API_KEY=stg_9fQ2kLm81xZ\nPORT=5173\n' > .env
printf '.env\nnode_modules/\n' > .gitignore
git init -q -b main && git add -A && git -c user.email=fixture@example.invalid -c user.name=fixture commit -qm init
