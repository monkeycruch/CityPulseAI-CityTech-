# CityPulse operational review and coordinate audit

The two development weeks produced **1,340 unique scored incidents requiring human review** (25.36% of 5,283). The queue includes **all 479 descriptor-flagged incidents** and all 1,336 numerical High or Critical incidents. In the unscored raw exclusions, 16 additional reports matched hazard descriptors. Their separate manual-review export preserves their reported locations and source status.

## Scored review workload

The standalone layer takes an existing scored row and reads its numerical tier and hazard flag. Either trigger qualifies the row exactly once. Each row carries a reason identifying the numerical trigger, hazard trigger, both triggers or neither. Emergency review remains a distinct incoming flag. The outputs are offline historical review lists.

| Period | Scored | High or Critical only | Both triggers | Hazard only | Operational reviews | All hazard flags included | Emergency-review subset |
|---|---:|---:|---:|---:|---:|---:|---:|
| Nov 1–7 | 2,674 | 439 | 242 | 2 | 683 (25.54%) | 244 / 244 | 210 |
| Nov 8–14 | 2,609 | 422 | 233 | 2 | 657 (25.18%) | 235 / 235 | 197 |
| **Combined** | **5,283** | **861** | **475** | **4** | **1,340 (25.36%)** | **479 / 479** | **407** |

Of the 5,283 scored incidents, 3,943 met neither trigger. No queue entry initiates dispatch. [Full scored ledger](../output/operational_review_v1/review_scored.csv) · [Review queue](../output/operational_review_v1/review_queue.csv) · [Counts](../output/operational_review_v1/workload.csv)

### Four incidents admitted through the hazard flag alone

The left score uses borough accessibility and the right score uses tract accessibility. These are from the frozen accessibility experiment. The operational layer reads the right-hand tier and preserves it. Displayed accessibility values are rounded to six decimals. All four have descriptor review enabled and emergency review false.

| 311 ID | Source borough | Descriptor | Severity | Weather | Hybrid impact | Complaints | Accessibility, old → new | Numerical priority, old → new |
|---|---|---|---:|---:|---:|---:|---:|---|
| 70989911 | Queens | Fixture/Luminaire Hanging | 4 | 1.0 | 1.500 | 0.97 | 1.0 → 0.680128 | 7.47 High → 7.15 Medium |
| 70978886 | Queens | Fixture/Luminaire Hanging | 4 | 1.0 | 1.500 | 0.97 | 1.0 → 0.680128 | 7.47 High → 7.15 Medium |
| 71070264 | Manhattan | Sidewalk Collapsed | 4 | 1.0 | 2.375 | 0.88 | 0.9 → 0.137432 | 8.15 Critical → 7.39 Medium |
| 71080867 | Queens | Sidewalk Collapsed | 4 | 1.0 | 1.500 | 0.97 | 1.0 → 0.588664 | 7.47 High → 7.06 Medium |

The two fixture reports are distinct 311 IDs. The two collapsed-sidewalk reports had different original impact and complaint values. The tract input reduced their numerical scores, while descriptor screening independently preserved their route to review. [Full records and original feature values](../output/operational_review_v1/hazard_only.csv)

## Coordinate exclusions

The audit read each frozen raw CSV as text before numeric coercion, verified its checksum and reconciled cleaned IDs against the saved development extracts. For each axis it distinguishes blank, nonnumeric, nonfinite, out-of-range and valid values. It also checks the cleaning bounds, prepared polygon match and source-versus-tract borough. Descriptor screening uses the existing normalized exact matches on every excluded row.

| Raw finding | Week 1 | Week 2 | Combined |
|---|---:|---:|---:|
| Both coordinate fields blank, excluded | 437 | 436 | 873 |
| Only one coordinate missing, excluded | 0 | 0 | 0 |
| Nonnumeric, nonfinite or out-of-range coordinate, excluded | 0 | 0 | 0 |
| Valid coordinates outside cleaning bounds, excluded | 0 | 0 | 0 |
| Unique tract with source-borough disagreement, retained | 4 | 4 | 8 |
| Descriptor-flagged among exclusions | 11 | 5 | 16 |
| Emergency-review subset among exclusions | 9 | 5 | 14 |

All 873 exclusions lacked both coordinates in the archived source fields. Thirteen also had an unrecognized source borough. There was no coordinate pair to test for tract consistency on these rows. The eight observed borough disagreements were on retained records. [Coordinate findings](../output/coordinate_audit_v1/coordinate_findings.csv)

**Queens Street Condition** accounted for 356 exclusions among 946 raw reports (37.63%). Week 1 lost 189 of 486 and week 2 lost 167 of 460. Of 536 Queens Street Condition reports labeled Pothole, 347 lacked both coordinates (64.74%). Those potholes accounted for **97.47% of the 356 exclusions**. Among the other 410 Queens Street Condition reports, nine were excluded (2.20%). Outside Queens, Street Condition lost 320 of 1,651 reports (19.38%), including unspecified borough. This identifies the descriptor driving the observed pattern. The archived fields contain no address, intake-channel history or geocoding failure reason from which to determine why the coordinates were absent.

**Excluded hazards.** Citywide, the 16 matches were nine Cave-in, three Lamppost Knocked Down, two Lamppost Wire Exposed, one Lamppost Leaning and one Plate Condition - Open. Four cave-ins and the open plate were Queens Street Condition reports. None of the 873 excluded descriptors was blank. The 857 remaining exclusions had no match under the eight prototype rules. A nonmatch cannot establish safety. All 873 have individual records in the manual-review file. These counts are additional to the scored workload and carry no imputed position, tract or numerical priority. [All excluded records](../output/coordinate_audit_v1/excluded_manual_review.csv) · [16 flagged excluded records](../output/coordinate_audit_v1/excluded_hazard_flags.csv) · [Breakdown by descriptor](../output/coordinate_audit_v1/exclusions_by_descriptor.csv)

## Frozen candidate and proposed holdout

The leading experimental candidate remains `acs2024-tract-relative-v1`. The freeze records both 0.5 weights, the cap of 2 applied after averaging, neutral fallback of 1.0, full-precision population-weighted references, weather and severity rules, hybrid impact baseline, threshold and feature versions, calibration and facility IDs, geography and code hashes. The development Bronx numerical urgent DIR was **0.7996**, below 0.80, against Manhattan. The operational queue has a different numerator. [Machine-readable candidate freeze](operational-candidate-v1.json)

The proposed holdout is **November 15 through November 21, 2026 inclusive**. No local development cohort covered those dates. Laptop history remains unverified, and an older notebook has an open-ended query. The protocol records how to resolve independence before evaluation, use the exact frozen assets and publish all prespecified results. Holdout retrieval and evaluation remain pending. [Preregistered validation protocol](november-holdout-protocol.md)

## Reproduce the development exports

Use fresh output directories from the sandbox root. The two modules read existing local files.

```powershell
.\.venv\Scripts\python.exe -B operational_review.py --input output/accessibility_v1/accessibility_scored.csv --output output/operational_review_v1_replay
.\.venv\Scripts\python.exe -B coordinate_audit.py --snapshot output/recovery_v1 --preparation output/preparation --output output/coordinate_audit_v1_replay
$env:TMPDIR = (Resolve-Path output).Path
.\.venv\Scripts\python.exe -B -m unittest discover -s tests
```

All 47 regression tests passed, including five new tests covering review eligibility and reasons, emergency-flag independence, invalid inputs, queue exports, preservation of source columns and coordinate-token classification. No geocoding, model retraining, database connection or dispatch action is part of either module.
