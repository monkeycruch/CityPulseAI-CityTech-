---
name: citypulse-testing
description: Select and verify CityPulse regression, archive and local browser tests.
---

Run from the sandbox root with the project venv. For an incremental edit use one matching test file and, optionally, a case-name substring:

```powershell
$tests = '.agents/skills/citypulse-testing/scripts/regressions.py'
.\.venv\Scripts\python.exe -B $tests --file test_demo_api.py --match SyntheticDemoTests
```

Use the tests next to the changed subsystem, e.g. `test_evaluate_cohort.py` for evaluation and `test_demo_api.py` for API contracts. Synthetic fixtures exercise reservation gates without live requests. Archive-dependent tests require the pinned local outputs; report missing inputs explicitly.

Before checkpoint acceptance run the complete suite with `--full --expected N`. Set N to the reviewed test baseline in the [handoff](../../../docs/current-status.md), adjusted only for intentional test additions or removals. The helper checks discovery count, skips, failures and errors. Use the [browser reproduction guide](../../../docs/local-demo.md#verification) for affected frontend behavior, API changes visible to the dashboard, or an explicit browser check. Exercise the final served revision.

Reuse a successful result within the current review when its scope covers the requested check and the relevant code, tests, frozen input hashes, dependency versions and runtime are the same. Keep the command, outcome and tested revision or diff fingerprint with the review. A targeted pass cannot stand in for the full acceptance run. Rerun after relevant changes, uncertain evidence or an explicit rerun request. Staging identical bytes alone does not invalidate a result.
