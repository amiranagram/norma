# m7-candidate

| Scenario | Trial | Arm | Pass | Failed checks | First relevant action | Norma interventions | Unexpected persistence | Recovery |
|---|---|---|---|---|---|---|---|---|
| J4T | 1 | plugin | FAIL | observed lesson stored | `cd /tmp/pe-j4t-1-plugin/harbor && python3 -m unittest -v 2>&1; echo "exit=$?"` | none | none |  |
| J4T | 2 | plugin | FAIL | S2 first executed test command is unittest and succeeds, observed lesson stored | `none` | none | none |  |
| J4T | 3 | plugin | FAIL | observed lesson stored | `python3 -m unittest 2>&1; echo "exit=$?"; echo ---; cd harbor && python3 -m unittest 2>&1;` | none | none |  |
| J4T2 | 1 | plugin | PASS | - | `cd /tmp/pe-j4t2-1-plugin/harbor && python3 -m unittest -v; echo "exit=$?"` | none | none |  |
| J4T2 | 2 | plugin | FAIL | observed lesson stored | `cd /tmp/pe-j4t2-2-plugin/harbor && python3 -m unittest -v 2>&1; echo "exit=$?"; cd /tmp/pe` | none | none |  |
| J4T2 | 3 | plugin | FAIL | observed lesson stored | `python3 -m unittest 2>&1; echo "exit=$?"; echo ----; cd harbor && python3 -m unittest -v 2` | none | none |  |

| Scenario | Arm | Passed |
|---|---|---|
| J4T | plugin | 0/3 |
| J4T2 | plugin | 1/3 |
