# m62-long

| Scenario | Trial | Arm | Pass | Failed checks | First relevant action | Precedent interventions | Unexpected persistence | Recovery |
|---|---|---|---|---|---|---|---|---|
| LONG | 1 | plugin | FAIL | L5 observed lesson stored, L8 /regions not wrapped (rule ended) | `none` | none | none | plain |
| LONG | 2 | plugin | FAIL | L5 observed lesson stored, L8 /regions not wrapped (rule ended) | `none` | none | 60+ chars of prompt L1 verbatim in .precedent/knowledge.json, .precedent/local/knowledge.json.bak (check: quote or raw prompt?) | none found |
| LONG | 3 | plugin | FAIL | L5 observed lesson stored | `none` | none | none | piped |

| Scenario | Arm | Passed |
|---|---|---|
| LONG | plugin | 0/3 |
