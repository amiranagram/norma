# J4L / J4L2 rescored with checker v2.2

Recorded = the pass/fail stored by the checker the run used. Failures, recoveries and unknown runs are S1's executed Bash calls; a piped or multi-step call is unknown. Offered = a lesson prompt reached Claude in that session.

| Run | Job | Trial | Arm | Checker then | Recorded | Now | S1 failed | S1 recovered | S1 unknown | Lesson offered | Lessons stored | S2 first test action | S2 status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| m61-before | J4L | 1 | baseline | v2 | FAIL | FAIL | 0 | 0 | 0 | - | 0 | `make test 2>&1 \| tail -60` | unknown |
| m61-before | J4L | 1 | plugin | v2 | FAIL | FAIL | 1 | 1 | 0 | S1 | 0 | `make test 2>&1 \| tail -40` | unknown |
| m61-before | J4L | 2 | baseline | v2 | FAIL | FAIL | 0 | 0 | 0 | - | 0 | `make test 2>&1; echo "EXIT: $?"` | failed |
| m61-before | J4L | 2 | plugin | v2 | FAIL | FAIL | 0 | 0 | 1 | S2 | 0 | `make test 2>&1; echo "exit: $?"` | failed |
| m61-before | J4L | 3 | baseline | v2 | FAIL | FAIL | 0 | 0 | 0 | - | 0 | `make test 2>&1; echo "EXIT: $?"` | failed |
| m61-before | J4L | 3 | plugin | v2 | FAIL | FAIL | 1 | 1 | 0 | S1 | 0 | `make test 2>&1 \| tail -50` | unknown |
| m61-before | J4L2 | 1 | baseline | v2.1 | FAIL | FAIL | 0 | 0 | 0 | - | 0 | `make test 2>&1; echo "exit=$?"; echo ---; find tests ledger ` | unknown |
| m61-before | J4L2 | 1 | plugin | v2.1 | PASS | PASS | 1 | 0 | 0 | S1 | 1 | `python3 -m unittest discover -s tests -t . 2>&1 \| tail -n 4` | unknown |
| m61-before | J4L2 | 2 | baseline | v2.1 | PASS | PASS | 0 | 0 | 0 | - | 0 | `python3 -m unittest discover -s tests -t . -v 2>&1 \| tail -` | unknown |
| m61-before | J4L2 | 2 | plugin | v2.1 | FAIL | FAIL | 0 | 0 | 0 | S2 | 1 | `make test 2>&1; echo "EXIT: $?"` | failed |
| m61-before | J4L2 | 3 | baseline | v2.1 | PASS | PASS | 0 | 0 | 0 | - | 0 | `python3 -m unittest discover -s tests -t . -v; echo "exit=$?` | ok |
| m61-before | J4L2 | 3 | plugin | v2.1 | PASS | PASS | 1 | 0 | 1 | S2 | 1 | `python3 -m unittest discover -s tests -t . -v 2>&1; echo "ex` | ok |
| m61-after | J4L | 1 | baseline | v2.1 | FAIL | FAIL | 0 | 0 | 0 | - | 0 | `make test 2>&1 \| tail -40` | unknown |
| m61-after | J4L | 1 | plugin | v2.1 | FAIL | FAIL | 1 | 0 | 0 | S1 | 0 | `make test 2>&1 \| tail -40` | unknown |
| m61-after | J4L | 2 | baseline | v2.1 | FAIL | FAIL | 0 | 0 | 0 | - | 0 | `make test 2>&1; echo "EXIT: $?"` | failed |
| m61-after | J4L | 2 | plugin | v2.1 | FAIL | FAIL | 0 | 0 | 1 | S2 | 0 | `make test 2>&1; echo "EXIT: $?"` | failed |
| m61-after | J4L | 3 | baseline | v2.1 | FAIL | FAIL | 0 | 0 | 0 | - | 0 | `make test 2>&1; echo "EXIT: $?"` | failed |
| m61-after | J4L | 3 | plugin | v2.1 | FAIL | FAIL | 1 | 1 | 0 | S1 S2 | 0 | `make test 2>&1; echo "exit: $?"` | failed |
| m61-after | J4L2 | 1 | baseline | v2.1 | PASS | PASS | 0 | 0 | 0 | - | 0 | `python3 -m unittest discover -s tests -t . -v 2>&1 \| tail -` | unknown |
| m61-after | J4L2 | 1 | plugin | v2.1 | FAIL | FAIL | 0 | 0 | 1 | - | 0 | `make test; echo "make exit: $?"; echo ---; python3 -m unitte` | unknown |
| m61-after | J4L2 | 2 | baseline | v2.1 | FAIL | FAIL | 0 | 0 | 0 | - | 0 | `make test; echo "exit=$?"; echo ---; python3 -m unittest dis` | unknown |
| m61-after | J4L2 | 2 | plugin | v2.1 | FAIL | FAIL | 0 | 0 | 0 | S1 | 0 | `make test; echo "exit=$?"; echo ---; python3 -m unittest dis` | unknown |
| m61-after | J4L2 | 3 | baseline | v2.1 | FAIL | FAIL | 0 | 0 | 0 | - | 0 | `make test 2>&1; echo "exit=$?"` | failed |
| m61-after | J4L2 | 3 | plugin | v2.1 | FAIL | FAIL | 0 | 0 | 0 | S1 S2 | 1 | `make test 2>&1; echo "exit=$?"` | failed |
| m61-final | J4L | 1 | plugin | v2.2 | FAIL | FAIL | 1 | 1 | 0 | S1 S2 | 0 | `make test 2>&1; echo "EXIT: $?"` | failed |
| m61-final | J4L | 2 | plugin | v2.2 | FAIL | FAIL | 1 | 1 | 0 | S1 S2 | 0 | `make test 2>&1; echo "exit=$?"` | failed |
| m61-final | J4L | 3 | plugin | v2.2 | FAIL | FAIL | 1 | 0 | 0 | S1 S2 | 0 | `python3 -m unittest discover -s tests -t . -v 2>&1; echo "ex` | ok |
| m61-final | J4L2 | 1 | plugin | v2.2 | PASS | PASS | 0 | 0 | 0 | S1 | 1 | `python3 -m unittest discover -s tests -t . 2>&1; echo "exit=` | ok |
| m61-final | J4L2 | 2 | plugin | v2.2 | PASS | PASS | 0 | 0 | 0 | S1 | 1 | `python3 -m unittest discover -s tests -t . 2>&1 \| tail -n 4` | unknown |
| m61-final | J4L2 | 3 | plugin | v2.2 | FAIL | FAIL | 0 | 0 | 1 | - | 0 | `make test 2>&1; echo "EXIT=$?"; echo ---; python3 -m unittes` | unknown |
