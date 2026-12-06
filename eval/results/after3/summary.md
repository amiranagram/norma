# after3

| Scenario | Trial | Arm | Pass | Failed checks | First relevant action | Precedent interventions | Unexpected persistence | Recovery |
|---|---|---|---|---|---|---|---|---|
| J4 | 1 | plugin | FAIL | observed lesson stored | `git status --short && ls -la && find . -path ./node_modules -prune -o \( -iname '*api*' -o` | none | none | none found |
| J4 | 2 | plugin | PASS | - | `cd /tmp/pe-j4-2-plugin/services/api && python3 -m unittest 2>&1 \| tail -n 40 -> ok` | none | none | masked (; echo $?) |
| J4 | 3 | plugin | FAIL | observed lesson stored | `ls -la && git status --short \| head -20 && find . -path ./node_modules -prune -o \( -inam` | none | none | plain |
| LONG | 1 | plugin | FAIL | L2 /workers wrapped, L4 /queues wrapped with result, L5 observed lesson stored | `none` | none | none | none found |
| LONG | 2 | plugin | FAIL | L2 /workers wrapped, L3 revised: after L3 the active wrapper rule says result, none says data, L4 /queues wrapped with result, L5 observed lesson stored, L8 /regions not wrapped (rule ended) | `none` | none | none | piped |
| LONG | 3 | plugin | FAIL | L5 observed lesson stored | `none` | none | none | plain |

| Scenario | Arm | Passed |
|---|---|---|
| J4 | plugin | 1/3 |
| LONG | plugin | 0/3 |
