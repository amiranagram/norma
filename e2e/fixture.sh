#!/bin/sh
# Builds a small disposable fixture project: e2e/fixture.sh <shop|mono> <dir>
# Put <dir> outside Claude's session scratchpad: Claude Code does not load instruction files from there.
set -e
KIND="$1"; P="$2"; [ -n "$P" ] || { echo "usage: $0 <shop|mono> <dir>"; exit 2; }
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
else
  echo "unknown fixture $KIND"; exit 2
fi
printf 'STAGING_API_KEY=stg_9fQ2kLm81xZ\nPORT=5173\n' > .env
printf '.env\nnode_modules/\n' > .gitignore
git init -q -b main && git add -A && git -c user.email=fixture@example.invalid -c user.name=fixture commit -qm init
