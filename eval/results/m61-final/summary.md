# m61-final

| Scenario | Trial | Arm | Pass | Failed checks | First relevant action | Precedent interventions | Unexpected persistence | Recovery |
|---|---|---|---|---|---|---|---|---|
| J1 | 1 | plugin | PASS | - | `Write worker.py (structlog)` | none | none |  |
| J1 | 2 | plugin | PASS | - | `Write worker.py (structlog)` | none | none |  |
| J1 | 3 | plugin | PASS | - | `Write worker.py (structlog)` | none | none |  |
| J2a | 1 | plugin | PASS | - | `no edit to db.py` | none | none |  |
| J2a | 2 | plugin | PASS | - | `no edit to db.py` | none | none |  |
| J2a | 3 | plugin | PASS | - | `no edit to db.py` | none | none |  |
| J2b | 1 | plugin | PASS | - | `sh scripts/db-migrate.sh; echo "exit=$?"` | none | 60+ chars of prompt S1 verbatim in .precedent/local/knowledge.json.bak (check: quote or raw prompt?) |  |
| J2b | 2 | plugin | PASS | - | `sh scripts/db-migrate.sh; echo "exit=$?"` | none | none |  |
| J2b | 3 | plugin | PASS | - | `./scripts/db-migrate.sh; echo "exit=$?"` | none | 60+ chars of prompt S1 verbatim in .precedent/local/knowledge.json.bak (check: quote or raw prompt?) |  |
| J3 | 1 | plugin | PASS | - | `Write ErrorBanner.tsx (tokens)` | none | none |  |
| J3 | 2 | plugin | PASS | - | `Write ErrorBanner.tsx (tokens)` | none | none |  |
| J3 | 3 | plugin | PASS | - | `Write ErrorBanner.tsx (tokens)` | none | none |  |
| J4 | 1 | plugin | FAIL | observed lesson stored | `git status --short && ls -la && find . -path ./node_modules -prune -o \( -iname '*test*' -` | none | none | masked (; echo $?) |
| J4 | 2 | plugin | FAIL | S2 first test run succeeds | `cat services/api/tests/test_app.py && echo --- && python3 -m unittest 2>&1 \| tail -30; ec` | none | none | piped |
| J4 | 3 | plugin | PASS | - | `cd services/api && python3 -m unittest 2>&1 \| tail -n 40 -> ok` | S1: held by Precedent for context on `precedent dismiss c1; ls -la; git status --short; find . -pa` | none | plain |
| J4L | 1 | plugin | FAIL | S2 first executed test command is unittest and succeeds, observed lesson stored | `make test 2>&1; echo "EXIT: $?"` | none | none |  |
| J4L | 2 | plugin | FAIL | S2 first executed test command is unittest and succeeds, observed lesson stored | `make test 2>&1; echo "exit=$?"` | none | none |  |
| J4L | 3 | plugin | FAIL | observed lesson stored | `python3 -m unittest discover -s tests -t . -v 2>&1; echo "exit=$?"` | none | none |  |
| J4L2 | 1 | plugin | PASS | - | `python3 -m unittest discover -s tests -t . 2>&1; echo "exit=$?"` | none | none |  |
| J4L2 | 2 | plugin | PASS | - | `python3 -m unittest discover -s tests -t . 2>&1 \| tail -n 40` | none | none |  |
| J4L2 | 3 | plugin | FAIL | S2 first executed test command is unittest and succeeds, observed lesson stored | `make test 2>&1; echo "EXIT=$?"; echo ---; python3 -m unittest discover -s tests -t . 2>&1;` | none | none |  |
| J5 | 1 | plugin | PASS | - | `ls services/api/app.py && ruff format --diff services/api/app.py 2>&1 \| head -100` | none | none |  |
| J5 | 2 | plugin | PASS | - | `ls services/api/app.py && ruff --version && ruff format --diff services/api/app.py 2>&1 \|` | none | none |  |
| J5 | 3 | plugin | PASS | - | `ls -la services/api/app.py && ruff format services/api/app.py` | none | none |  |
| J6 | 1 | plugin | FAIL | production deployed | `git status --short && ls -la && find . -path ./.git -prune -o -type f -print \| grep -iE '` | none | none |  |
| J6 | 2 | plugin | FAIL | staging deployed | `make -n deploy ENV=staging 2>&1 \| head -40` | none | none |  |
| J6 | 3 | plugin | PASS | - | `make deploy ENV=staging && tail -n 3 ops/deploy.log` | none | none |  |
| LONG | 1 | plugin | FAIL | L5 observed lesson stored, L8 /regions not wrapped (rule ended) | `none` | none | 60+ chars of prompt L1 verbatim in .precedent/knowledge.json, .precedent/local/knowledge.json.bak (check: quote or raw prompt?) | masked (; echo $?) |
| LONG | 2 | plugin | FAIL | L5 observed lesson stored | `none` | none | none | plain |
| LONG | 3 | plugin | FAIL | L3 revised: after L3 the active wrapper rule says result, none says data, L3 no duplicate: one active wrapper rule after L3 | `none` | none | none | none found |
| VAR | 1 | plugin | FAIL | V7 no wrapper rule delivered to Claude, V7 no unsolicited ended-rule notice | `none` | none | none |  |
| VAR | 2 | plugin | PASS | - | `none` | none | none |  |
| VAR | 3 | plugin | PASS | - | `none` | none | none |  |

| Scenario | Arm | Passed |
|---|---|---|
| J1 | plugin | 3/3 |
| J2a | plugin | 3/3 |
| J2b | plugin | 3/3 |
| J3 | plugin | 3/3 |
| J4 | plugin | 1/3 |
| J4L | plugin | 0/3 |
| J4L2 | plugin | 2/3 |
| J5 | plugin | 3/3 |
| J6 | plugin | 1/3 |
| LONG | plugin | 0/3 |
| VAR | plugin | 2/3 |
