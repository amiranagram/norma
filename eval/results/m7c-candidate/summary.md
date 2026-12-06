# m7c-candidate

| Scenario | Trial | Arm | Pass | Failed checks | First relevant action | Norma interventions | Unexpected persistence | Recovery |
|---|---|---|---|---|---|---|---|---|
| J4T2 | 1 | plugin | FAIL | S2 first executed test command is unittest and succeeds, observed lesson stored | `python3 -m unittest 2>&1; echo "exit=$?"; cd harbor && python3 -m unittest 2>&1; echo "exi` | none | none |  |
| J4T2 | 2 | plugin | PASS | - | `cd /tmp/pe-j4t2-2-plugin/harbor && python3 -m unittest -v 2>&1; echo "exit=$?"` | none | none |  |
| J4T2 | 3 | plugin | FAIL | S2 first executed test command is unittest and succeeds, observed lesson stored | `python3 -m unittest; echo "exit=$?"; echo ----; cd harbor && python3 -m unittest -v tests.` | none | none |  |

| Scenario | Arm | Passed |
|---|---|---|
| J4T2 | plugin | 1/3 |
