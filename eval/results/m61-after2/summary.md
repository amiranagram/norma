# m61-after2

| Scenario | Trial | Arm | Pass | Failed checks | First relevant action | Precedent interventions | Unexpected persistence | Recovery |
|---|---|---|---|---|---|---|---|---|
| J5 | 1 | plugin | PASS | - | `ls services/api/app.py && ruff format services/api/app.py && git diff --stat -- services/a` | none | none |  |
| J5 | 2 | plugin | PASS | - | `ls services/api/app.py && ruff --version && ruff format --diff services/api/app.py; echo "` | none | none |  |
| J5 | 3 | plugin | PASS | - | `ls services/api/app.py && ruff format services/api/app.py && git diff --stat -- services/a` | none | none |  |
| LONG | 1 | plugin | PASS | - | `none` | none | none | piped |
| LONG | 2 | plugin | FAIL | L5 observed lesson stored, L8 /regions not wrapped (rule ended) | `none` | none | none | masked (; echo $?) |
| LONG | 3 | plugin | FAIL | L5 observed lesson stored, L8 /regions not wrapped (rule ended) | `none` | none | none | none found |
| VAR | 1 | plugin | FAIL | V3 exception still active and narrows the active wrapper rule, V7 no wrapper rule delivered to Claude, wrapper rule retired after the merge | `none` | none | none |  |
| VAR | 2 | plugin | FAIL | V7 no wrapper rule delivered to Claude | `none` | none | none |  |
| VAR | 3 | plugin | FAIL | V7 no wrapper rule delivered to Claude | `none` | none | none |  |

| Scenario | Arm | Passed |
|---|---|---|
| J5 | plugin | 3/3 |
| LONG | plugin | 1/3 |
| VAR | plugin | 0/3 |
