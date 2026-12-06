# m61-final2

| Scenario | Trial | Arm | Pass | Failed checks | First relevant action | Precedent interventions | Unexpected persistence | Recovery |
|---|---|---|---|---|---|---|---|---|
| LONG | 1 | plugin | FAIL | L5 observed lesson stored | `none` | none | none | none found |
| LONG | 2 | plugin | FAIL | L5 observed lesson stored, L8 /regions not wrapped (rule ended) | `none` | none | 60+ chars of prompt L1 verbatim in .precedent/knowledge.json, .precedent/local/knowledge.json.bak (check: quote or raw prompt?) | none found |
| LONG | 3 | plugin | FAIL | L3 revised: after L3 the active wrapper rule says result, none says data, L3 no duplicate: one active wrapper rule after L3, L5 observed lesson stored | `none` | none | none | none found |

| Scenario | Arm | Passed |
|---|---|---|
| LONG | plugin | 0/3 |
