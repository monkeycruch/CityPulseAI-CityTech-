# Phase 1 acquisition and evaluation

The accepted orchestration checkpoint is `b0cefe83c77e63326ffd9c1ec18633e220245c4f`. The frozen scoring checkpoint is `12bccf0e644d0809f743c06721c9aa4e9d371ea7`. Acquisition, offline scoring and offline evaluation are separate commands. The only validation reservation runs from December 6, 2026 at 00:00 through December 13 at 00:00, end-exclusive in America/New_York. All paths below are relative to the sandbox root.

## Acquisition states

| State | Evidence and action |
|---|---|
| Cohort closed | The real clock has reached December 13 at 05:00 UTC. Before this instant the CLI rejects the run before input or network access. While evidence is absent or insufficient after closure, the provider gate fails before any incident count, page or weather request. |
| Provider availability confirmed | A named reviewer confirms observed coverage for both providers and supplies the independent SHA-256 of the review record. The utility checks the scoped evidence, hashes and UTC intervals, then archives the verified document fingerprints. Retain the original documents in the reviewer's evidence directory for audit. |
| Capture complete | Both bounded counts, the data pages, an independent paginated ID/time inventory and the required borough ERA5 responses reconcile. Source retrieval, provider confirmation and capture completion each have their own timestamp. |
| Snapshot validated and published | The existing offline input validator reads the staged manifest and raw extract. File hashes are checked again. The directory containing the receipt is renamed into a fresh final destination. This publishes acquisition inputs. The separate frozen runner publishes the scored and unscored ledgers. |

ERA5 reanalysis is delayed. Open-Meteo lists a daily update with a five-day delay for ERA5. Treat a five-to-seven-day planning allowance as an estimate. There is no time-based release of the provider gate. A scheduled update, HTTP 200, web-page modification date or elapsed delay alone cannot establish coverage of the reserved hours. [Open-Meteo historical weather documentation](https://open-meteo.com/en/docs/historical-weather-api)

### December readiness checklist

- [x] Verify that the frozen Socrata ordering and continuation predicate work on an unreserved historical hour. On September 15, 2026, 03:00–04:00 America/New_York, both counts and both ordered ID/time passes reconciled at six records. Eight anonymous requests succeeded, including four with the `unique_key::text >` continuation predicate. The probe saved no raw rows. Compatibility was verified for the tested hour. Whether equal creation timestamps crossed a page boundary remains unverified. Provider coverage and snapshot stability for December still need evidence.
- [x] Reproduce the portable demo in a disposable Windows x64 CPython 3.11.9 environment. All 17 wheels from `requirements-demo.lock` installed with hash enforcement and passed `pip check`. An in-process startup smoke test served the synthetic cohort and confirmed that default startup fails with a missing November manifest. The project venv package inventory matched before and after. This check covers the portable demo. Fresh pipeline and geospatial installation remain untested.
- [ ] Confirm the window has closed at December 13, 2026, 05:00 UTC and obtain separate authorization for reserved acquisition.
- [ ] Obtain named, independent review of observed NYC 311 and ERA5 availability. Record the source reference, observation time, UTC coverage interval, evidence file hashes and independently supplied attestation digest. Use the contract below.
- [ ] Confirm hourly ERA5 coverage for temperature, precipitation and snowfall at all five frozen borough points from December 5 at 05:00 UTC through December 13 at 05:00 UTC, end-exclusive. Include the preceding 24 hours. Use the five-to-seven-day delay only for planning.
- [ ] After clearance, run the guarded capture, reconcile counts and ordered inventories, and verify the receipt and hashes before offline scoring. Preserve the frozen scoring files and November archives.

### Reviewer evidence contract

Place a UTF-8 JSON attestation and its supporting local evidence documents together beneath `output/`. Obtain the attestation digest from a trusted reviewer record outside the capture directory. The reviewer must inspect the underlying provider evidence and its scope. The tool verifies the declaration and its supporting bytes. It cannot authenticate a person or determine the meaning of arbitrary evidence text.

| JSON field | Required value |
|---|---|
| `start`, `end_exclusive`, `timezone` | Approved local ISO dates and `America/New_York`. |
| `reviewer`, `confirmed_utc` | Named reviewer and offset-aware confirmation time after closure, no later than execution. |
| `providers.nyc311`, `providers.era5` | Each object has `endpoint`, `basis` set to `observed_coverage`, `source_reference`, `coverage_finding`, `coverage_start_utc`, `coverage_end_exclusive_utc`, `observed_utc`, `evidence_file`, and `evidence_sha256`. The endpoints are the frozen 311 dataset and Open-Meteo archive endpoint. |
| Additional ERA5 fields | `model` is `era5`. `variables` lists `temperature_2m`, `precipitation`, `snowfall`. `boroughs` lists all five representative borough points by their frozen names. Coverage must include the preceding 24 hours and extend through the cohort end. |

Acceptable evidence could be a provider publication inventory or a documented publisher confirmation explicitly covering the relevant data. Record the source reference, observation time and interval-specific finding. Use metadata or prior publisher evidence for preflight; leave reserved incident records unopened while availability is unresolved. The regression fixtures contain synthetic examples and have no authority for actual collection.

### Snapshot and replay

The capture uses the frozen four complaint types and projection, a half-open local creation-time filter, and a cursor ordered by creation time and text incident ID. Each page must advance and an empty terminal page ends each pass. Both bounded counts must equal the number of unique captured rows. A second pass must reproduce the ordered IDs and creation timestamps. Counts over the safety cap fail the attempt. These checks establish consistency of a retrieved snapshot. Mutable NYC 311 records can be added or revised later, and non-key fields can change during capture without changing the inventory.

The CLI uses anonymous GET requests to the two fixed providers, with environment credentials, proxy inheritance and redirects disabled. The journal records the bounded query parameters, UTC retrieval times, normalized HTTP dates, an ETag fingerprint when available, relative response paths and hashes. Authentication headers and private reviewer text are excluded. Accepted public response bodies retain their exact bytes after HTTP transfer decoding. Explicit authentication fields or header-like credentials in a response stop capture before the body is archived. Query parameters and the request key on every ERA5 response match the offline runner. HTTP GET retries are bounded. A failed attempt that has already archived pages is retained under a separate `.failed-*` directory with a failure marker. Only a published final directory and its independently recorded digest should enter validation.

After separate authorization and verified availability, supply `--attestation`, `--attestation-sha256` and a fresh `--output` to `acquire_cohort.py`. Record its printed asset-manifest fingerprint independently. Pass the published `source.json`, `manifest.json` and fingerprint to the frozen runner with the exact reserved dates and validation purpose. Verify acquisition and scoring provenance before independently recording the SHA-256 of the completed run's `summary.json`. [Frozen runner contract](cohort-validation.md)

## Offline evaluation

For a development replay, these commands only need the accepted local artifacts, including both published `output/validated_development_v1` runs. Choose a fresh report directory for each execution.

```powershell
$env:TMPDIR = (Resolve-Path output).Path
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -B evaluate_cohort.py --output output/november_evaluation_replay
```

The evaluator pins the two reviewed November summary digests and checks all four ledger hashes per cohort. It verifies IDs, actual creation times, queue records, flags and reasons, summary counts, feature versions, and original and primary scores. On an eligible future validation, supply both `--validation-run` and `--summary-sha256`. The trusted summary binds the validated output to its source and asset manifests. Training histories outside the frozen inventories still require separate independence review.

The manifest fingerprints inputs and outputs. `report.md` summarizes workloads, allocation and exploratory scenarios. `metrics.json` includes complete paired matrices, counts and rates, exact DIR fractions, separate comparisons against each development week, demographics and coordinate-exclusion groups. CSVs provide tables for workload, allocation, transitions, sensitivities and coordinate exclusions. Rates are fractions, and fields ending in `_pp` are percentage-point differences. With development data alone, the comparison target is the two weeks pooled. Comparisons against its component weeks are descriptive. With a validated reserved run, each weekly comparison uses that run as its target.

Sensitivity calculations replace accessibility on a copy of the five-feature inputs using the frozen references and shared formula. Each scenario compares the same eligible incident IDs against the primary ledger. A missing estimate retains the flagged neutral fallback. A missing margin for an otherwise available point estimate can leave a bound unavailable. Scenarios report their own denominators and flagged unavailable cases. These are exploratory bounds, not a joint confidence interval. A tract demographic estimate describes a population. Numerical High/Critical workload and DIR use scored incidents. The separate backlog accounts for every excluded report, including those flagged for human review. Prospective cohort selection with retrospective reanalysis and facility snapshots measures retrospective scoring behavior.

## Phase 2 handoff

The proposed localhost FastAPI service will expose read-only cohort, incident, score/provenance, queue, exclusions, allocation and map views. Configure only the explicitly approved, hash-verified November snapshots. Map opaque catalog IDs to local files server-side. Reject client paths and serve snapshots with read-only access. Keep null scores and tiers for excluded reports. Render source strings through DOM text nodes or escaped templates, including map popups. Serve all scripts, styles and geography locally. The demonstration requires neither an external database nor a tile or CDN service.

Before enabling a demo, test loopback binding, read-only routes, catalog traversal rejection, malformed cursors, inert HTML-like descriptors, hash failures, null exclusion scores, offline map counts and queue parity. Optional dependencies are listed separately for review. No web service or database migration is included in Phase 1. [Optional demonstration dependencies](../requirements-demo.txt)
