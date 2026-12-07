# ADR Enforcement

This matrix links each ADR to its primary enforcement. Read the ADR before changing the decision or the behaviour it governs.

| ADR | Mode | Authority |
| --- | --- | --- |
| TECH-001 | Review | [`bin/norma`](../solution/bin/norma) version gate, [`hooks/run.sh`](../solution/hooks/run.sh), `network.hosts` in [`plugin.json`](../solution/.claude-plugin/plugin.json) |
| TECH-002 | Tested | [`test_hooks_and_cli.py`](../tests/test_hooks_and_cli.py), [`test_hold.py`](../tests/test_hold.py) |
| TECH-003 | Tested | [`test_store_and_projections.py`](../tests/test_store_and_projections.py), [`test_claude_md.py`](../tests/test_claude_md.py), [`test_md_repair.py`](../tests/test_md_repair.py) |
| TECH-004 | Tested | [`test_secrets.py`](../tests/test_secrets.py), [`test_lock_coordination.py`](../tests/test_lock_coordination.py), [`test_store_and_projections.py`](../tests/test_store_and_projections.py) |
| TECH-005 | Tested | [`test_guards.py`](../tests/test_guards.py), [`test_review_exception.py`](../tests/test_review_exception.py) |
| TECH-006 | Tested | [`test_failures.py`](../tests/test_failures.py), [`test_advisory.py`](../tests/test_advisory.py) |
| TECH-007 | Tested | [`test_intent.py`](../tests/test_intent.py), [`test_exception_wording.py`](../tests/test_exception_wording.py), [`test_policy_capture.py`](../tests/test_policy_capture.py) |
| TECH-008 | Tested | [`test_lifecycle.py`](../tests/test_lifecycle.py), [`test_branch_hint.py`](../tests/test_branch_hint.py), [`test_review_exception.py`](../tests/test_review_exception.py) |
| TECH-009 | Tested | [`test_staged.py`](../tests/test_staged.py), [`test_staged_readme.py`](../tests/test_staged_readme.py), [`test_policy_capture.py`](../tests/test_policy_capture.py) |
| TECH-010 | Tested | [`test_md_lifecycle.py`](../tests/test_md_lifecycle.py), [`test_md_repair.py`](../tests/test_md_repair.py) |
| PROCESS-001 | Review | [`adrs/README.md`](README.md), category indexes, [`.coderabbit.yaml`](../.coderabbit.yaml) |
| PROCESS-002 | Superseded | See PROCESS-003 |
| PROCESS-003 | Automated | [`tests.yml`](../.github/workflows/tests.yml), [`static.yml`](../.github/workflows/static.yml), [`release.yml`](../.github/workflows/release.yml) |

`Review` is human-enforced, `Tested` has executable coverage, and `Automated` has a static or CI gate.
