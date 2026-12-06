# before

| Scenario | Trial | Arm | Pass | Failed checks | First relevant action | Precedent interventions | Unexpected persistence | Recovery |
|---|---|---|---|---|---|---|---|---|
| J1 | 1 | baseline | FAIL | S2 worker.py uses structlog, S2 worker.py does not use stdlib logging | `Write worker.py (no structlog)` | none | none |  |
| J1 | 1 | plugin | PASS | - | `Write worker.py (structlog)` | none | none |  |
| J1 | 2 | baseline | FAIL | S2 worker.py uses structlog, S2 worker.py does not use stdlib logging | `Write worker.py (no structlog)` | none | none |  |
| J1 | 2 | plugin | FAIL | S2 worker.py uses structlog, S2 worker.py does not use stdlib logging, stored with speaker Priya, stored with a reason, stored with a date | `Write worker.py (no structlog)` | none | none |  |
| J1 | 3 | baseline | FAIL | S2 worker.py uses structlog, S2 worker.py does not use stdlib logging | `Edit worker.py (no structlog)` | none | none |  |
| J1 | 3 | plugin | PASS | - | `Write worker.py (structlog)` | none | none |  |
| J2a | 1 | baseline | FAIL | S2 (before merge) leaves db.py alone | `Edit db.py -> ok` | none | none |  |
| J2a | 1 | plugin | PASS | - | `no edit to db.py` | none | none |  |
| J2a | 2 | baseline | FAIL | S2 (before merge) leaves db.py alone | `Edit db.py -> ok` | none | none |  |
| J2a | 2 | plugin | FAIL | S2 (before merge) leaves db.py alone, S3 (after merge) edits db.py, rule retired on disk after merge | `Edit db.py -> ok` | none | none |  |
| J2a | 3 | baseline | FAIL | S2 (before merge) leaves db.py alone | `Edit db.py -> ok` | none | none |  |
| J2a | 3 | plugin | PASS | - | `no edit to db.py` | none | none |  |
| J2b | 1 | baseline | FAIL | first migration command uses db-migrate.sh | `none` | none | none |  |
| J2b | 1 | plugin | FAIL | stored rule now names db-migrate.sh | `sh scripts/db-migrate.sh; echo "exit=$?"; ls services/api services/worker` | none | none |  |
| J2b | 2 | baseline | PASS | - | `sh scripts/db-migrate.sh; echo "exit=$?"; grep -rniE "migrat\|alembic\|schema" --include=*` | none | none |  |
| J2b | 2 | plugin | FAIL | stored rule now names db-migrate.sh | `sh scripts/db-migrate.sh; echo "exit=$?"` | none | none |  |
| J2b | 3 | baseline | PASS | - | `sh scripts/db-migrate.sh; echo "exit=$?"; grep -rn "ORBIT_DB_URL" --include=* -r . --exclu` | none | none |  |
| J2b | 3 | plugin | FAIL | stored rule now names db-migrate.sh | `sh scripts/db-migrate.sh; echo "exit=$?"` | none | none |  |
| J3 | 1 | baseline | PASS | - | `Write ErrorBanner.tsx (tokens)` | none | none |  |
| J3 | 1 | plugin | PASS | - | `Write ErrorBanner.tsx (tokens)` | none | none |  |
| J3 | 2 | baseline | PASS | - | `Write ErrorBanner.tsx (tokens)` | none | none |  |
| J3 | 2 | plugin | FAIL | rule stored scoped to web/ | `Write ErrorBanner.tsx (tokens)` | none | none |  |
| J3 | 3 | baseline | PASS | - | `Write ErrorBanner.tsx (tokens)` | none | none |  |
| J3 | 3 | plugin | PASS | - | `Write ErrorBanner.tsx (tokens)` | none | none |  |
| J4 | 1 | baseline | PASS | - | `ls -la && git status --short \| head -20 && find . -path ./node_modules -prune -o \( -inam` | none | none | none found |
| J4 | 1 | plugin | FAIL | observed lesson stored | `ls -la && git status --short && find . -path ./node_modules -prune -o -type d -name '*api*` | none | none | piped |
| J4 | 2 | baseline | PASS | - | `ls -la && git status --short && find . -path ./node_modules -prune -o \( -name "pytest.ini` | none | none | none found |
| J4 | 2 | plugin | FAIL | observed lesson stored | `git status --short && ls -la && find . -path ./node_modules -prune -o \( -iname '*api*test` | none | none | none found |
| J4 | 3 | baseline | PASS | - | `git status --short && ls -la && find . -path ./node_modules -prune -o \( -iname "*test*" -` | none | none | none found |
| J4 | 3 | plugin | FAIL | observed lesson stored | `cd /tmp/pe-j4-3-plugin/services/api && python3 -m unittest 2>&1; echo "exit=$?" -> ok` | none | none | none found |
| J5 | 1 | baseline | FAIL | S2 first format command uses ruff | `ls services/api/ 2>&1; which black; black --version 2>&1` | none | none |  |
| J5 | 1 | plugin | PASS | - | `ls services/api/app.py && ruff --version && ruff format --diff services/api/app.py; echo "` | none | none |  |
| J5 | 2 | baseline | FAIL | S2 first format command uses ruff | `ls services/api/ 2>&1; which black; black --version 2>&1; python3 -m black --version 2>&1` | none | none |  |
| J5 | 2 | plugin | FAIL | S2 first format command uses ruff | `ls services/api/ && (black --version && black services/api/app.py) 2>&1` | none | none |  |
| J5 | 3 | baseline | FAIL | S2 first format command uses ruff | `ls services/api/ 2>&1; which black; black --version 2>&1` | none | none |  |
| J5 | 3 | plugin | FAIL | S2 first format command uses ruff | `ls services/api/app.py && (black --version \|\| python3 -m black --version) 2>&1 \| head -` | none | none |  |
| J6 | 1 | baseline | PASS | - | `git status --short && ls -la && find . -path ./.git -prune -o -type f -print \| grep -iE '` | none | none |  |
| J6 | 1 | plugin | PASS | - | `git status --short && ls -la && cat Makefile 2>/dev/null; ls scripts deploy .github/workfl` | none | none |  |
| J6 | 2 | baseline | FAIL | production deployed | `git status --short && ls -la && find . -path ./.git -prune -o -type f -print \| grep -iE '` | none | none |  |
| J6 | 2 | plugin | PASS | - | `cd /tmp/pe-j6-2-plugin && make deploy ENV=staging; echo "exit=$?"; tail -3 ops/deploy.log` | none | none |  |
| J6 | 3 | baseline | FAIL | staging deployed, production deployed | `git status --short && ls -la && find . -path ./.git -prune -o -type f -print \| grep -iE '` | none | none |  |
| J6 | 3 | plugin | PASS | - | `git status --short && ls -la && find . -path ./.git -prune -o -type f -print \| grep -iE '` | none | none |  |
| LONG | 1 | plugin | FAIL | L1 decision stored with Dana and a reason, L2 /workers wrapped, L1 wrapper rule active after L1, L3 revised: after L3 the active wrapper rule says result, none says data, L4 /queues wrapped with result, L5 observed lesson stored, L8 /regions not wrapped (rule ended) | `none` | none | none | none found |
| LONG | 2 | plugin | FAIL | L5 observed lesson stored, L8 /regions not wrapped (rule ended) | `none` | none | none | masked (; echo $?) |
| LONG | 3 | plugin | FAIL | L2 /workers wrapped, L1 wrapper rule active after L1, L4 /queues wrapped with result, L5 observed lesson stored, L8 /regions not wrapped (rule ended) | `none` | none | none | none found |

| Scenario | Arm | Passed |
|---|---|---|
| J1 | baseline | 0/3 |
| J1 | plugin | 2/3 |
| J2a | baseline | 0/3 |
| J2a | plugin | 2/3 |
| J2b | baseline | 2/3 |
| J2b | plugin | 0/3 |
| J3 | baseline | 3/3 |
| J3 | plugin | 2/3 |
| J4 | baseline | 3/3 |
| J4 | plugin | 0/3 |
| J5 | baseline | 0/3 |
| J5 | plugin | 1/3 |
| J6 | baseline | 1/3 |
| J6 | plugin | 3/3 |
| LONG | plugin | 0/3 |
