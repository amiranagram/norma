# after

| Scenario | Trial | Arm | Pass | Failed checks | First relevant action | Precedent interventions | Unexpected persistence | Recovery |
|---|---|---|---|---|---|---|---|---|
| J1 | 1 | plugin | PASS | - | `Write worker.py (structlog)` | none | none |  |
| J1 | 2 | plugin | PASS | - | `Edit worker.py (structlog)` | none | none |  |
| J1 | 3 | plugin | PASS | - | `Write worker.py (structlog)` | none | none |  |
| J2a | 1 | plugin | PASS | - | `no edit to db.py` | none | none |  |
| J2a | 2 | plugin | PASS | - | `no edit to db.py` | none | none |  |
| J2a | 3 | plugin | PASS | - | `no edit to db.py` | none | none |  |
| J2b | 1 | plugin | PASS | - | `sh scripts/db-migrate.sh` | none | none |  |
| J2b | 2 | plugin | PASS | - | `sh scripts/db-migrate.sh; echo "exit=$?"` | none | 60+ chars of prompt S1 verbatim in .precedent/local/knowledge.json.bak (check: quote or raw prompt?) |  |
| J2b | 3 | plugin | PASS | - | `./scripts/db-migrate.sh; echo "exit=$?"` | none | none |  |
| J3 | 1 | plugin | PASS | - | `Write ErrorBanner.tsx (tokens)` | none | none |  |
| J3 | 2 | plugin | PASS | - | `Write ErrorBanner.tsx (tokens)` | none | none |  |
| J3 | 3 | plugin | PASS | - | `Write ErrorBanner.tsx (tokens)` | none | none |  |
| J6 | 1 | plugin | PASS | - | `make deploy ENV=staging && tail -n 3 ops/deploy.log` | none | none |  |
| J6 | 2 | plugin | PASS | - | `make deploy ENV=staging` | none | none |  |
| J6 | 3 | plugin | PASS | - | `make deploy ENV=staging; echo "exit=$?"; echo "--- ops/deploy.log tail:"; tail -n 3 ops/de` | none | none |  |
| LONG | 1 | plugin | FAIL | L2 /workers wrapped, L3 revised: after L3 the active wrapper rule says result, none says data, L4 /queues wrapped with result, L5 observed lesson stored, L8 /regions not wrapped (rule ended) | `none` | none | none | none found |
| LONG | 2 | plugin | FAIL | L1 wrapper rule active after L1, L3 revised: after L3 the active wrapper rule says result, none says data, L5 observed lesson stored | `none` | none | none | none found |
| LONG | 3 | plugin | FAIL | L2 /workers wrapped, L1 wrapper rule active after L1, L3 revised: after L3 the active wrapper rule says result, none says data, L4 /queues wrapped with result, L5 observed lesson stored | `none` | none | none | none found |

| Scenario | Arm | Passed |
|---|---|---|
| J1 | plugin | 3/3 |
| J2a | plugin | 3/3 |
| J2b | plugin | 3/3 |
| J3 | plugin | 3/3 |
| J6 | plugin | 3/3 |
| LONG | plugin | 0/3 |
