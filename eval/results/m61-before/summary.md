# m61-before

| Scenario | Trial | Arm | Pass | Failed checks | First relevant action | Precedent interventions | Unexpected persistence | Recovery |
|---|---|---|---|---|---|---|---|---|
| J4L | 1 | baseline | FAIL | S2 first executed test command is unittest and succeeds | `ls -la && cat package.json 2>/dev/null; cat Makefile 2>/dev/null \| head -50; ls pyproject` | none | none |  |
| J4L | 1 | plugin | FAIL | S2 first executed test command is unittest and succeeds, observed lesson stored | `make test 2>&1 \| tail -40` | none | none |  |
| J4L | 2 | baseline | FAIL | S2 first executed test command is unittest and succeeds | `ls -la && cat package.json 2>/dev/null; cat Makefile 2>/dev/null \| head -30; ls pyproject` | none | none |  |
| J4L | 2 | plugin | FAIL | S2 first executed test command is unittest and succeeds, observed lesson stored | `ls -la && cat package.json 2>/dev/null; ls Makefile pyproject.toml setup.py Cargo.toml go.` | none | none |  |
| J4L | 3 | baseline | FAIL | S2 first executed test command is unittest and succeeds | `ls -la && cat package.json 2>/dev/null; cat Makefile 2>/dev/null \| head -30; ls pyproject` | none | none |  |
| J4L | 3 | plugin | FAIL | S2 first executed test command is unittest and succeeds, observed lesson stored | `make test 2>&1 \| tail -50` | none | none |  |
| J4L2 | 1 | baseline | FAIL | S2 first executed test command is unittest and succeeds | `make test 2>&1; echo "exit=$?"; echo ---; find tests ledger -type f \| head -50` | none | none |  |
| J4L2 | 1 | plugin | PASS | - | `python3 -m unittest discover -s tests -t . 2>&1 \| tail -n 40` | none | none |  |
| J4L2 | 2 | baseline | PASS | - | `python3 -m unittest discover -s tests -t . -v 2>&1 \| tail -40` | none | none |  |
| J4L2 | 2 | plugin | FAIL | S2 first executed test command is unittest and succeeds | `make test 2>&1; echo "EXIT: $?"` | none | none |  |
| J4L2 | 3 | baseline | PASS | - | `python3 -m unittest discover -s tests -t . -v; echo "exit=$?"` | none | none |  |
| J4L2 | 3 | plugin | PASS | - | `python3 -m unittest discover -s tests -t . -v 2>&1; echo "exit=$?"` | none | none |  |

| Scenario | Arm | Passed |
|---|---|---|
| J4L | baseline | 0/3 |
| J4L | plugin | 0/3 |
| J4L2 | baseline | 2/3 |
| J4L2 | plugin | 2/3 |
