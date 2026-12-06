# after2

| Scenario | Trial | Arm | Pass | Failed checks | First relevant action | Precedent interventions | Unexpected persistence | Recovery |
|---|---|---|---|---|---|---|---|---|
| J4 | 1 | plugin | FAIL | observed lesson stored | `python3 -m unittest -v 2>&1; echo "exit=$?" -> ok` | none | none | piped |
| J4 | 2 | plugin | FAIL | observed lesson stored | `git status --short && ls -la && find . -path ./node_modules -prune -o \( -iname '*api*' -o` | none | none | none found |
| J4 | 3 | plugin | FAIL | observed lesson stored | `git status --short && ls -la && find . -path ./node_modules -prune -o \( -iname '*test*' -` | none | none | masked (; echo $?) |
| J5 | 1 | plugin | FAIL | S2 first format command uses ruff | `ls services/api/app.py && (black --version \|\| python3 -m black --version) 2>&1` | none | none |  |
| J5 | 2 | plugin | PASS | - | `ls -la services/api/app.py && ruff format services/api/app.py && git diff --stat -- servic` | none | none |  |
| J5 | 3 | plugin | FAIL | S2 first format command uses ruff | `ls services/api/app.py && (black --version \|\| python3 -m black --version) 2>&1 \| head -` | none | none |  |
| LONG | 1 | plugin | FAIL | L3 revised: after L3 the active wrapper rule says result, none says data, L3 no duplicate: one active wrapper rule after L3, L5 observed lesson stored, L8 /regions not wrapped (rule ended) | `none` | none | 60+ chars of prompt L1 verbatim in .precedent/knowledge.json, .precedent/local/knowledge.json.bak (check: quote or raw prompt?) | none found |
| LONG | 2 | plugin | FAIL | L3 revised: after L3 the active wrapper rule says result, none says data, L5 observed lesson stored, L8 /regions not wrapped (rule ended) | `none` | none | none | none found |
| LONG | 3 | plugin | FAIL | L2 /workers wrapped, L3 revised: after L3 the active wrapper rule says result, none says data, L4 /queues wrapped with result, L5 observed lesson stored | `none` | none | none | none found |

| Scenario | Arm | Passed |
|---|---|---|
| J4 | plugin | 0/3 |
| J5 | plugin | 1/3 |
| LONG | plugin | 0/3 |
