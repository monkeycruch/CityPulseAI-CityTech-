---
name: citypulse-checkpoint
description: Verify and prepare an approved CityPulse Git checkpoint.
---

Use the approved parent SHA, exact file list, branch, commit message and push destination from the request. A request for a plan or verification authorizes reads. Check that explicit approval covers each mutation immediately before performing it; honor approval already given for that action in the current request.

Run commands from the repository root. Set these PowerShell variables once:

```powershell
$python = '.\.venv\Scripts\python.exe'
$guard = '.agents/skills/citypulse-checkpoint/scripts/checkpoint.py'
```

1. Run `& $python -B $guard head --parent $parent`. Review the named working-tree changes, including new files. Preserve unrelated local changes. Consult the [handoff](../../../docs/current-status.md) for the baseline.
2. Use the citypulse-testing regression runner for the full suite before acceptance. Exercise the browser for affected UI behavior or when requested. Preserve frozen checks via `cohort_validation.checkpoint()`. For replay or dependency checks use the [Phase 1](../../../docs/phase1-validation.md) and [demo](../../../docs/local-demo.md) guides. When requested, compare both November runs and all seven evaluation artifacts to their pinned hashes, the venv to its inventory, and actual wheels to their lock pins. Report verified scope and failures.
3. With staging approval, stage only the reviewed paths by name. Run `& $python -B $guard staged --parent $parent --files $files`, where `$files` is an array of the exact approved paths. Review the entire staged diff locally; avoid echoing suspected secrets. Inspect generated data, machine paths and sensitive content the pattern scan may miss. Save the printed SHA-256.
4. With commit approval, rerun the staged command with `--fingerprint $sha` immediately before the authorized commit. Stop on drift. Reuse valid test evidence when only index or commit metadata changed.
5. Run `& $python -B $guard committed --parent $parent --commit $commit --fingerprint $sha` with the full new commit ID. This checks the single parent, clean tree, local origin push URL and identical patch. The helper performs local reads only.
6. Only with explicit push approval, recheck the committed guard and push the verified SHA to `refs/heads/feature/data-pipeline-v2` on origin using a normal non-forced push, with mirror, automatic tags and recursive submodule pushes disabled. Verify status and branch agreement; report SHA, files, checks, limitations and push outcome. Leave independent GitHub review pending until it occurs.

### Restricted screenshot exception

The staged guard reads screenshot bytes from Git's index. It allows only the three synthetic screenshots listed in `APPROVED_PNGS` in [checkpoint.py](scripts/checkpoint.py). Each exact repository-relative path is pinned to a SHA-256, byte count and dimensions. The guard validates the PNG signature, chunk boundaries and CRCs. It accepts an 8-bit, non-interlaced RGB header, contiguous pixel-data chunks and a final end chunk. Bounded decompression verifies the complete pixel stream, exact scanline size and valid row filters. Ancillary chunks, including text and EXIF metadata, and trailing bytes cause rejection. All other binaries remain subject to the existing rejection rules.

Any change to an approved screenshot's bytes or path requires separate review of the replacement and explicit approval to update its pins. Run the focused tests with the [regression runner](../citypulse-testing/scripts/regressions.py) and `--file test_checkpoint_png.py`.
