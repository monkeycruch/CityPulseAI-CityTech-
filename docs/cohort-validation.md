# Single-cohort validation and orchestration

**Current reservation.** The only approved independent validation cohort is **December 6, 2026 00:00 to December 13, 2026 00:00, end-exclusive, America/New_York**. No retrieval or inspection is authorized before the cohort closes and required source data become available. The offline runner has no acquisition command. November 15–22 was superseded because prior use could not be excluded. Its original protocol and decision documents remain fingerprinted historical records. [Historical assessment](development-validation-checkpoint.md) · [Frozen decision and approved reservation](development-checkpoint.json)

## Implementation plan for review

| Step | Input-validation safeguard | Frozen behavior used |
|---|---|---|
| 1. Gate access | Check the requested dates and purpose before opening cohort files. Reject empty/reversed windows, development overlap with the reservation, other validation windows, and early access in NYC time. | The committed checkpoint identifies the reservation. |
| 2. Verify inputs | Anchor the checkpoint at Git commit `12bccf0e644d0809f743c06721c9aa4e9d371ea7`. Check source files with their recorded text line endings, archive/member hashes, manifests, references and replay fingerprints. Recompute the October calibration fingerprint, facility content ID and ACS references. Verify cohort-specific raw, weather and any archived hybrid file against its recorded hashes. | Use the same October calibration, facility snapshot, ACS table, TIGER boundaries and scoring code. |
| 3. Process one cohort | Accept one half-open date range. Require unique, nonblank source IDs and local creation dates in range. Reconstruct from raw and offline hourly weather; verify any archived hybrid input against the reconstruction by ID. Reject mismatched or missing profile, composite feature version, weather/impact/hazard/scoring versions, baseline, normalization, calibration ID and facility ID. Validate accessibility and operational versions at their respective stages. | Call the existing cleaner, V3, ERA5, facility impact, point-to-tract join, equal-weight accessibility, descriptor screen and operational review functions. |
| 4. Check decisions | Require a finite score in **[1.0, 14.5]**, exact formula/tier replay and valid boolean flags. Reject **emergency = true, hazard = false** with incident IDs for investigation. No published queue is produced for a failed run. | Preserve the numerical score and tier. The operational rule remains High or Critical **OR** hazard review. Emergency review remains a separate flag. |
| 5. Reconcile and publish | Require disjoint scored and excluded IDs covering the raw extract exactly. Verify queue membership and both kinds of flag by raw ID. Preserve all exclusions and original coordinate tokens in a separate manual-review export. Publish the completed run in a fresh directory with hashes. | Missing coordinates remain unscored; missing required demographics on an eligible incident retain the flagged 1.0 fallback. |

This layer introduces acceptance checks around the frozen functions. An inconsistent emergency flag fails validation rather than promoting or demoting a numerical tier or rewriting a flag. The original direct scripts and their 47 regression tests are retained as checkpoint evidence. For a new cohort, invoke the validated entry point; the legacy single-input CLI alone does not apply the new guarantees. [Validator](../cohort_validation.py) · [Orchestrator](../validate_cohort.py)

## Offline input contract

Use a local snapshot under `output/`. Supply a previously recorded SHA-256 for its asset manifest. The input provider is responsible for the identity and availability of new source captures. An independently recorded hash binds the bytes used for replay; it cannot establish what was available in real time.

- The asset manifest contains a `files` object mapping relative paths under its directory to SHA-256 values. Include the cohort's `source.json`, adjacent `raw.csv`, all ERA5 files used beneath `weather_cache/`, and the cohort's `impact/impact_scored.csv` if supplied. Store manifests and inputs as immutable snapshots. The raw source manifest declares the 311 endpoint, inclusive start, exclusive end, retrieval time, number of records and raw CSV checksum, as in the recovery snapshot.
- After the validation window closes, the source manifest must also include `readiness.available_utc` (an offset-aware timestamp when all inputs became available) and `readiness.era5_files` (the list of ready, request-keyed cache filenames). Availability and raw retrieval must be recorded after the cutoff and no later than run time. The runner checks the readiness inventory before opening raw rows, permits only inventoried weather requests, and requires complete hourly coverage through the frozen weather code. Missing files stop the run. No fallback uses seasonal weather or a newly downloaded facility snapshot.
- Each run covers exactly its declared NYC window. Synthetic or real development cohorts may use any disjoint dates with the requisite assets. Missing or duplicate source IDs and unreliable date membership stop publication for source investigation. The raw snapshot remains available in full. December validation also checks IDs against the archived October and two November cohorts. Any additional training inventories must be checked before claiming independent validation, especially if winter/spring data are recovered later.
- Outputs are `scored.csv`, `scored_queue.csv`, `excluded.csv`, `excluded_hazards.csv` and `summary.json`. The latter records both source manifest identities, weather requests and response hashes, checkpoint SHA, dates, purpose, counts and output hashes. Duplicate or malformed inputs and missing frozen artifacts must be resolved before accepting a run. The original freeze includes historical replay files; retain the archived project artifacts alongside a checkout.

The runner rejects an overlapping request before it opens cohort inputs. For a declared development window, it checks the manifest dates, fingerprints the raw CSV, and parses the creation timestamp of **every** row before loading the other columns. The timestamp check and full parse use the same in-memory bytes. An optional archived hybrid CSV passes the same date gate, and its timestamps must agree with the raw reconstruction by incident ID. Detecting a mislabeled CSV requires reading its bytes. This guard covers the offline runner; access to local files and legacy scripts is governed separately.

Queue consumers should open only the requested final run directory. The runner writes all four ledgers and their summary to a temporary sibling, then publishes them together with one same-filesystem directory rename. An existing destination causes the run to fail. Regression tests inject a write failure after the staged queue exists and check that the failed destination is absent and a previous successful run is intact. A process or machine crash can leave temporary staging files for cleanup.

## Reproduce on development data

From the sandbox root, choose a fresh output directory. This command reads the week 1 snapshot only as cohort input and verifies the previously archived checkpoint artifacts.

```powershell
$frozen = Get-Content -Raw docs/development-checkpoint.json | ConvertFrom-Json
$assetHash = $frozen.manifest_sha256.'output/recovery_v1/manifest.json'
.\.venv\Scripts\python.exe -B validate_cohort.py --start 2026-11-01 --end 2026-11-08 --purpose development --source output/recovery_v1/week1/source.json --assets output/recovery_v1/manifest.json --assets-sha256 $assetHash --output output/validated_replay/week1
$env:TMPDIR = (Resolve-Path output).Path
.\.venv\Scripts\python.exe -B -m unittest discover -s tests
```

Independent runs of the two November development weeks reconciled all 6,156 raw IDs, including 873 excluded records, 1,340 scored reviews and 16 excluded hazard flags. By original ID, the numerical scores, tiers, five input features, assigned GEOIDs, fallback flags, hazard/emergency flags and queue reasons matched the archived outputs exactly. Repeating each run reproduced its four ledgers and provenance summary. All 57 regression tests passed, including ten new checks for the separate layer. Tests of the reservation use synthetic dates and metadata. Neither replay read reserved records.

## Research comparisons and later validation

Retain the deterministic formula as primary. RF and XGBoost are proposed research comparisons against formula-generated tiers. They share the frozen enriched features, train only on the proposed January/March/October cohorts after recovery, and use November 1–15 solely as development evaluation. The December cohort is sealed from model selection, training, benchmarking and inspection. The complete experiment proposal is pending review. [Research design](enriched-model-experiment.md)

Once authorized and eligible, report December coverage, exclusions by borough/descriptor, fallback and uncertainty, tier distributions, review workloads, allocation rates and unrounded DIR against Manhattan alongside both development weeks. Prospective cohort selection with retrospective ERA5 and facility inputs does not measure live deployment performance. The validator is an input and queue integrity check, not a deployment or dispatch system.
