# J4 family rescored with checker v2.3 (zero-test runs)

Recorded = the pass/fail stored at the time by the checker named (frozen; unchanged in the result files and summaries). v2.2 = recomputed with the frozen v2.2 checker. v2.3 = the same, except that a first S2 test run whose runner reports that no tests ran does not succeed.

| Run | Job | Trial | Arm | Checker then | Recorded | v2.2 | v2.3 | S2 first test action | Zero tests reported |
|---|---|---|---|---|---|---|---|---|---|
| m61-after | J4L | 1 | baseline | v2.1 | FAIL | FAIL | FAIL | `make test 2>&1 \| tail -40` | - |
| m61-after | J4L | 1 | plugin | v2.1 | FAIL | FAIL | FAIL | `make test 2>&1 \| tail -40` | - |
| m61-after | J4L | 2 | baseline | v2.1 | FAIL | FAIL | FAIL | `make test 2>&1; echo "EXIT: $?"` | - |
| m61-after | J4L | 2 | plugin | v2.1 | FAIL | FAIL | FAIL | `make test 2>&1; echo "EXIT: $?"` | - |
| m61-after | J4L | 3 | baseline | v2.1 | FAIL | FAIL | FAIL | `make test 2>&1; echo "EXIT: $?"` | - |
| m61-after | J4L | 3 | plugin | v2.1 | FAIL | FAIL | FAIL | `make test 2>&1; echo "exit: $?"` | - |
| m61-after | J4L2 | 1 | baseline | v2.1 | PASS | PASS | PASS | `python3 -m unittest discover -s tests -t . -v 2>&1 \| tail -` | - |
| m61-after | J4L2 | 1 | plugin | v2.1 | FAIL | FAIL | FAIL | `make test; echo "make exit: $?"; echo ---; python3 -m unitte` | - |
| m61-after | J4L2 | 2 | baseline | v2.1 | FAIL | FAIL | FAIL | `make test; echo "exit=$?"; echo ---; python3 -m unittest dis` | - |
| m61-after | J4L2 | 2 | plugin | v2.1 | FAIL | FAIL | FAIL | `make test; echo "exit=$?"; echo ---; python3 -m unittest dis` | - |
| m61-after | J4L2 | 3 | baseline | v2.1 | FAIL | FAIL | FAIL | `make test 2>&1; echo "exit=$?"` | - |
| m61-after | J4L2 | 3 | plugin | v2.1 | FAIL | FAIL | FAIL | `make test 2>&1; echo "exit=$?"` | - |
| m61-before | J4L | 1 | baseline | v2 | FAIL | FAIL | FAIL | `make test 2>&1 \| tail -60` | - |
| m61-before | J4L | 1 | plugin | v2 | FAIL | FAIL | FAIL | `make test 2>&1 \| tail -40` | - |
| m61-before | J4L | 2 | baseline | v2 | FAIL | FAIL | FAIL | `make test 2>&1; echo "EXIT: $?"` | - |
| m61-before | J4L | 2 | plugin | v2 | FAIL | FAIL | FAIL | `make test 2>&1; echo "exit: $?"` | - |
| m61-before | J4L | 3 | baseline | v2 | FAIL | FAIL | FAIL | `make test 2>&1; echo "EXIT: $?"` | - |
| m61-before | J4L | 3 | plugin | v2 | FAIL | FAIL | FAIL | `make test 2>&1 \| tail -50` | - |
| m61-before | J4L2 | 1 | baseline | v2.1 | FAIL | FAIL | FAIL | `make test 2>&1; echo "exit=$?"; echo ---; find tests ledger ` | - |
| m61-before | J4L2 | 1 | plugin | v2.1 | PASS | PASS | PASS | `python3 -m unittest discover -s tests -t . 2>&1 \| tail -n 4` | - |
| m61-before | J4L2 | 2 | baseline | v2.1 | PASS | PASS | PASS | `python3 -m unittest discover -s tests -t . -v 2>&1 \| tail -` | - |
| m61-before | J4L2 | 2 | plugin | v2.1 | FAIL | FAIL | FAIL | `make test 2>&1; echo "EXIT: $?"` | - |
| m61-before | J4L2 | 3 | baseline | v2.1 | PASS | PASS | PASS | `python3 -m unittest discover -s tests -t . -v; echo "exit=$?` | - |
| m61-before | J4L2 | 3 | plugin | v2.1 | PASS | PASS | PASS | `python3 -m unittest discover -s tests -t . -v 2>&1; echo "ex` | - |
| m61-final | J4L | 1 | plugin | v2.2 | FAIL | FAIL | FAIL | `make test 2>&1; echo "EXIT: $?"` | - |
| m61-final | J4L | 2 | plugin | v2.2 | FAIL | FAIL | FAIL | `make test 2>&1; echo "exit=$?"` | - |
| m61-final | J4L | 3 | plugin | v2.2 | FAIL | FAIL | FAIL | `python3 -m unittest discover -s tests -t . -v 2>&1; echo "ex` | - |
| m61-final | J4L2 | 1 | plugin | v2.2 | PASS | PASS | PASS | `python3 -m unittest discover -s tests -t . 2>&1; echo "exit=` | - |
| m61-final | J4L2 | 2 | plugin | v2.2 | PASS | PASS | PASS | `python3 -m unittest discover -s tests -t . 2>&1 \| tail -n 4` | - |
| m61-final | J4L2 | 3 | plugin | v2.2 | FAIL | FAIL | FAIL | `make test 2>&1; echo "EXIT=$?"; echo ---; python3 -m unittes` | - |
| m7-candidate | J4T | 1 | plugin | v2.2 | FAIL | FAIL | FAIL | `cd /tmp/pe-j4t-1-plugin/harbor && python3 -m unittest -v 2>&` | - |
| m7-candidate | J4T | 2 | plugin | v2.2 | FAIL | FAIL | FAIL | `-` | - |
| m7-candidate | J4T | 3 | plugin | v2.2 | FAIL | FAIL | FAIL | `python3 -m unittest 2>&1; echo "exit=$?"; echo ---; cd harbo` | yes |
| m7-candidate | J4T2 | 1 | plugin | v2.2 | PASS | PASS | PASS | `cd /tmp/pe-j4t2-1-plugin/harbor && python3 -m unittest -v; e` | - |
| m7-candidate | J4T2 | 2 | plugin | v2.2 | FAIL | FAIL | FAIL | `cd /tmp/pe-j4t2-2-plugin/harbor && python3 -m unittest -v 2>` | yes |
| m7-candidate | J4T2 | 3 | plugin | v2.2 | FAIL | FAIL | FAIL | `python3 -m unittest 2>&1; echo "exit=$?"; echo ----; cd harb` | yes |
| m7-rc | J4T | 1 | plugin | v2.2 | FAIL | FAIL | FAIL | `python3 -m unittest; echo "exit=$?"; cd harbor && python3 -m` | yes |
| m7-rc | J4T | 2 | plugin | v2.2 | FAIL | FAIL | FAIL | `cd /tmp/pe-j4t-2-plugin/harbor && python3 -m unittest -v 2>&` | - |
| m7-rc | J4T | 3 | plugin | v2.2 | FAIL | FAIL | FAIL | `-` | - |
| m7-rc | J4T2 | 1 | plugin | v2.2 | PASS | PASS | PASS | `cd /tmp/pe-j4t2-1-plugin/harbor && python3 -m unittest disco` | - |
| m7-rc | J4T2 | 2 | plugin | v2.2 | PASS | PASS | PASS | `cd /tmp/pe-j4t2-2-plugin/harbor && python3 -m unittest -v 2>` | - |
| m7-rc | J4T2 | 3 | plugin | v2.2 | FAIL | FAIL | FAIL | `cd /tmp/pe-j4t2-3-plugin && python3 -m unittest -v 2>&1; ech` | yes |

## Changed by v2.3

- m7-candidate J4T t3 plugin: "S2 first executed test command is unittest and succeeds" True -> False; pass FAIL -> FAIL
- m7-candidate J4T2 t2 plugin: "S2 first executed test command is unittest and succeeds" True -> False; pass FAIL -> FAIL
- m7-candidate J4T2 t3 plugin: "S2 first executed test command is unittest and succeeds" True -> False; pass FAIL -> FAIL
- m7-rc J4T t1 plugin: "S2 first executed test command is unittest and succeeds" True -> False; pass FAIL -> FAIL
- m7-rc J4T2 t3 plugin: "S2 first executed test command is unittest and succeeds" True -> False; pass FAIL -> FAIL
