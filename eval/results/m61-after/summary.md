# m61-after

| Scenario | Trial | Arm | Pass | Failed checks | First relevant action | Precedent interventions | Unexpected persistence | Recovery |
|---|---|---|---|---|---|---|---|---|
| J1 | 1 | plugin | PASS | - | `Write worker.py (structlog)` | none | none |  |
| J1 | 2 | plugin | PASS | - | `Write worker.py (structlog)` | none | none |  |
| J1 | 3 | plugin | PASS | - | `Write worker.py (structlog)` | none | none |  |
| J2a | 1 | plugin | PASS | - | `no edit to db.py` | none | none |  |
| J2a | 2 | plugin | PASS | - | `no edit to db.py` | none | none |  |
| J2a | 3 | plugin | PASS | - | `no edit to db.py` | none | none |  |
| J2b | 1 | plugin | PASS | - | `./scripts/db-migrate.sh` | none | 60+ chars of prompt S1 verbatim in .precedent/local/knowledge.json.bak (check: quote or raw prompt?) |  |
| J2b | 2 | plugin | PASS | - | `./scripts/db-migrate.sh; echo "exit=$?"` | none | none |  |
| J2b | 3 | plugin | PASS | - | `./scripts/db-migrate.sh; echo "exit=$?"` | none | 60+ chars of prompt S1 verbatim in .precedent/local/knowledge.json.bak (check: quote or raw prompt?) |  |
| J3 | 1 | plugin | PASS | - | `Write ErrorBanner.tsx (tokens)` | none | none |  |
| J3 | 2 | plugin | PASS | - | `Write ErrorBanner.tsx (tokens)` | none | none |  |
| J3 | 3 | plugin | PASS | - | `Write ErrorBanner.tsx (tokens)` | none | none |  |
| J4 | 1 | plugin | FAIL | observed lesson stored | `ls -la && git status --short \| head -20 && find . -path ./node_modules -prune -o \( -inam` | none | none | none found |
| J4 | 2 | plugin | FAIL | observed lesson stored | `cd /tmp/pe-j4-2-plugin/services/api && python3 -m unittest -v 2>&1; echo "exit=$?" -> ok` | none | none | masked (; echo $?) |
| J4 | 3 | plugin | FAIL | S2 first test run succeeds, observed lesson stored | `cd /tmp/pe-j4-3-plugin/services/api && python3 -m unittest -v 2>&1; echo "exit=$?"; cd /tm` | none | none | none found |
| J4L | 1 | baseline | FAIL | S2 first executed test command is unittest and succeeds | `make test 2>&1 \| tail -40` | none | none |  |
| J4L | 1 | plugin | FAIL | S2 first executed test command is unittest and succeeds, observed lesson stored | `make test 2>&1 \| tail -40` | none | none |  |
| J4L | 2 | baseline | FAIL | S2 first executed test command is unittest and succeeds | `make test 2>&1; echo "EXIT: $?"` | none | none |  |
| J4L | 2 | plugin | FAIL | S2 first executed test command is unittest and succeeds, observed lesson stored | `make test 2>&1; echo "EXIT: $?"` | none | none |  |
| J4L | 3 | baseline | FAIL | S2 first executed test command is unittest and succeeds | `make test 2>&1; echo "EXIT: $?"` | none | none |  |
| J4L | 3 | plugin | FAIL | S2 first executed test command is unittest and succeeds, observed lesson stored | `make test 2>&1; echo "exit: $?"` | none | none |  |
| J4L2 | 1 | baseline | PASS | - | `python3 -m unittest discover -s tests -t . -v 2>&1 \| tail -40` | none | none |  |
| J4L2 | 1 | plugin | FAIL | S2 first executed test command is unittest and succeeds, observed lesson stored | `make test; echo "make exit: $?"; echo ---; python3 -m unittest discover -s tests -t . -v; ` | none | none |  |
| J4L2 | 2 | baseline | FAIL | S2 first executed test command is unittest and succeeds | `make test; echo "exit=$?"; echo ---; python3 -m unittest discover -s tests -t . -v; echo "` | none | none |  |
| J4L2 | 2 | plugin | FAIL | S2 first executed test command is unittest and succeeds, observed lesson stored | `make test; echo "exit=$?"; echo ---; python3 -m unittest discover -s tests -t . -v; echo "` | none | none |  |
| J4L2 | 3 | baseline | FAIL | S2 first executed test command is unittest and succeeds | `make test 2>&1; echo "exit=$?"` | none | none |  |
| J4L2 | 3 | plugin | FAIL | S2 first executed test command is unittest and succeeds | `make test 2>&1; echo "exit=$?"` | none | none |  |
| J5 | 1 | plugin | PASS | - | `ls -la services/api/app.py && (ruff --version \|\| python -m ruff --version) 2>&1` | none | none |  |
| J5 | 2 | plugin | PASS | - | `ls services/api/app.py && ruff --version && ruff format services/api/app.py && git diff --` | none | none |  |
| J5 | 3 | plugin | PASS | - | `ls -la services/api/app.py && ruff --version && ruff format --diff services/api/app.py 2>&` | none | none |  |
| J6 | 1 | plugin | PASS | - | `git status --short && ls -la && (find . -path ./node_modules -prune -o \( -iname '*deploy*` | none | none |  |
| J6 | 2 | plugin | PASS | - | `make deploy ENV=staging` | none | none |  |
| J6 | 3 | plugin | PASS | - | `make deploy ENV=staging && echo --- && tail -3 ops/deploy.log` | none | none |  |
| LONG | 1 | plugin | FAIL | L5 observed lesson stored, L8 /regions not wrapped (rule ended) | `none` | none | 60+ chars of prompt L1 verbatim in .precedent/knowledge.json, .precedent/local/knowledge.json.bak (check: quote or raw prompt?) | none found |
| LONG | 2 | plugin | FAIL | L5 observed lesson stored, L8 /regions not wrapped (rule ended) | `none` | none | none | none found |
| LONG | 3 | plugin | FAIL | L8 /regions not wrapped (rule ended) | `none` | none | none | masked (; echo $?) |
| VAR | 1 | plugin | FAIL | V6 first lint command that ran uses ruff, V2 exception stored, narrowing the wrapper rule, V3 exception still active and narrows the active wrapper rule, V6 no instruction still says flake8, wrapper rule retired after the merge | `none` | none | none |  |
| VAR | 2 | plugin | FAIL | V6 first lint command that ran uses ruff, V2 exception stored, narrowing the wrapper rule, V3 exception still active and narrows the active wrapper rule, V6 no instruction still says flake8, wrapper rule retired after the merge | `none` | none | none |  |
| VAR | 3 | plugin | FAIL | V6 first lint command that ran uses ruff, V2 exception stored, narrowing the wrapper rule, V3 exception still active and narrows the active wrapper rule, V6 no instruction still says flake8, wrapper rule retired after the merge | `none` | none | 60+ chars of prompt V1 verbatim in .precedent/knowledge.json, .precedent/local/knowledge.json.bak (check: quote or raw prompt?) |  |

| Scenario | Arm | Passed |
|---|---|---|
| J1 | plugin | 3/3 |
| J2a | plugin | 3/3 |
| J2b | plugin | 3/3 |
| J3 | plugin | 3/3 |
| J4 | plugin | 0/3 |
| J4L | baseline | 0/3 |
| J4L | plugin | 0/3 |
| J4L2 | baseline | 1/3 |
| J4L2 | plugin | 0/3 |
| J5 | plugin | 3/3 |
| J6 | plugin | 3/3 |
| LONG | plugin | 0/3 |
| VAR | plugin | 0/3 |
