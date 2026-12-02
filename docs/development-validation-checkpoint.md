# CityPulse development checkpoint and temporal validation decision

**December 1, 2026.** The frozen candidate remains `acs2024-tract-relative-v1` on `feature/data-pipeline-v2`, based on commit `376c570`. All eight requested counts reconciled by original 311 ID. Prior use of the November 15–22 window could not be ruled out. No incidents or evaluation results for that window were fetched or inspected.

## Two processing paths

| Decision | Processing and output | Reporting denominator |
|---|---|---|
| Coordinates pass the cleaning rules and the incident is otherwise eligible | Keep the original source borough. Compute severity, historical weather, hybrid facility impact, frozen complaint calibration and tract accessibility. An unavailable required demographic estimate receives the frozen, flagged accessibility fallback of 1.0. Assign the numerical score and tier. Independently screen the descriptor. Add the ID to the scored operational queue when its tier is High or Critical, its hazard flag is true, or both. | Use scored incidents for numerical tier distributions, urgent allocation rates and DIR. Count an operational queue ID once and record each trigger. |
| Coordinates are missing or unusable | Retain the source ID, raw coordinate fields, descriptor, status and exclusion reason in the manual data-quality backlog. Screen the descriptor with the same hazard rules and retain the emergency-review flag separately. Flagged rows form an identifiable subset of that backlog. Tract, accessibility, numerical score and tier remain unassigned. | Use raw or excluded counts, explicitly labeled, for data-quality and unscored hazard coverage. Include only the hazard-flagged subset when combining triggered reviews across paths. |

All 873 development exclusions had both coordinate fields blank. A missing coordinate and a missing demographic estimate have different consequences: only a spatially eligible, scored incident can receive the demographic fallback. The two paths produce human-review records; neither initiates dispatch. [Scored queue and exclusion investigation](operational-review-v1.md)

## Verified development totals

| Measure | Nov 1–7 | Nov 8–14 | Combined |
|---|---:|---:|---:|
| Raw reports | 3,111 | 3,045 | **6,156** |
| Scored incidents | 2,674 | 2,609 | **5,283** |
| Unscored data-quality backlog | 437 | 436 | **873** |
| Numerical High or Critical | 681 | 655 | **1,336** |
| Scored operational reviews | 683 | 657 | **1,340** |
| Additional unscored hazard reviews | 11 | 5 | **16** |
| Combined priority-triggered or hazard-triggered reviews | 694 | 662 | **1,356** |
| Combined hazard flags | 255 | 240 | **495** |
| Combined emergency-review flags | 219 | 202 | **421** |

The two raw extracts equal the disjoint union of the scored IDs and excluded IDs. The scored review queue contains all 1,336 numerical High/Critical incidents plus four other scored hazard flags. The excluded backlog contains 16 hazard flags and 857 other data-quality cases. Each of the 16 is already among the 873 backlog IDs. Across both paths, 479 + 16 = 495 hazard flags and 407 + 14 = 421 emergency-review flags. Counts were checked against the descriptor rules on raw records as well as the exported flags and queue IDs. [Checkpoint counts and checksums](development-checkpoint.json)

## Historical independence assessment

The metadata review was confined to the sandbox. It covered working notebooks, saved notebook output date evidence, local Git branches, remote-tracking refs already present locally, reflog-reachable history, historical CSV inventory, the recovery manifest and source-window manifests. No proposed holdout scores, distributions or incident outcomes were examined.

| Evidence | What it establishes |
|---|---|
| Recovery manifests and experiment history | October calibration ends November 1. Development week 1 ends November 8 and week 2 ends November 15, all end-exclusive. The recorded January and March windows also precede the proposed week. No reviewed run manifest identifies November 15–22 as an input. |
| Five historical notebook blobs plus working copies | The real-311 notebook fetches up to 10,000 newest qualifying rows, ordered by creation date, with a lower date bound in January 2024 and no upper bound. Its current copy has no saved outputs. An earlier version has 21 saved outputs; the dates found in saved text run from April 14 to May 4, 2026. The other historical notebooks supply no dated inventory for the proposed week. |
| Historical Git data | Creation dates in all 10,000 rows of the saved scored CSV span April 12–May 5, 2026. The saved prediction CSV has neither a creation date nor a 311 unique key. No local history search identified an explicit run targeting the November week. |
| Outstanding gap | The dated export establishes the scope of one historical snapshot. The open-ended notebook could have returned different rows in a later laptop run. There is no complete laptop execution or input-ID inventory in the sandbox. |

**Decision:** The evidence does not establish the historical week's independence. No November holdout validation metrics are available. The existing prospective decision rules and frozen assets remain available in the [validation protocol](november-holdout-protocol.md).

## Proposed prospective replacement

Reserve **December 6, 2026 at 00:00 through December 13, 2026 at 00:00, end-exclusive, America/New_York**, subject to review. This seven-day Sunday-to-Sunday cohort begins after the freeze and matches the development weeks' weekday mix. Keep it outside exploratory analysis and training. Preserve the freeze and protocol hashes before the window opens. Collect and evaluate once the window closes and the prescribed historical weather inputs are complete.

Use the existing protocol's eligibility and unique-ID checks, fixed October calibration, archived FacDB and TIGER files, ACS snapshot and references, weather, severity, hazard rules, equal weights, cap, fallback and thresholds. Report raw and cleaned counts, backlog and descriptor coverage, coordinate exclusions by source borough and descriptor, tract match and fallback coverage, complete tier distributions, operational and hazard review counts, borough urgent rates and unrounded DIR, uncertainty scenarios, and differences from **each** development week. Show borough numerators, denominators and Manhattan's reference rate. Record any missing inputs as evaluation limitations. The observed development Bronx DIR remains 0.7996, below 0.80. No holdout outcome selects weights or thresholds.

Prospective reservation protects against selecting a convenient week after observing its outcomes. Scoring after the fact with ERA5 reanalysis and the frozen facility snapshot still measures retrospective behavior on a prospectively specified cohort. Actual deployment performance would require incident-time input availability, timestamps and observed operational outcomes. No collection job or live deployment was started.

## Reproducibility and proposed commit

The candidate's 18 file fingerprints, 55 recovery files, four Census cache files, five boundary archive member fingerprints, calibration fingerprint, facility content ID, and full-precision ACS references verified. The October and development source manifests and downstream artifact hashes are separately identifiable. An offline replay from the frozen inputs regenerated all 24 tabular/JSON outputs of tract preparation, accessibility comparison, operational review and coordinate auditing byte for byte. The checkpoint records the replayed file hashes, frozen manifest hashes and verified dependency versions. All **47 regression tests passed** on Python 3.11.9 in the project virtual environment, and `pip check` found no broken requirements. [Candidate freeze](operational-candidate-v1.json) · [Replay manifest](development-checkpoint.json)

Proposed commit message:

```text
Add frozen tract accessibility scoring and reconcile scored and unscored review workloads
```

The following 17 project files make up the proposed commit.

| Group | Files |
|---|---|
| Data recovery and preparation | `cache_census.py`, `recover_development.py`, `prepare_tracts.py`, `requirements-geo.txt` |
| Experimental scoring and review | `accessibility_data.py`, `operational_review.py`, `coordinate_audit.py` |
| Regression coverage | `tests/test_tracts.py`, `tests/test_accessibility_data.py`, `tests/test_operational_review.py` |
| Methodology and validation | `docs/tract-preparation.md`, `docs/accessibility-v1.md`, `docs/operational-review-v1.md`, `docs/operational-candidate-v1.json`, `docs/november-holdout-protocol.md`, `docs/development-validation-checkpoint.md`, `docs/development-checkpoint.json` |

The source-data and result links in these reports refer to local, Git-ignored artifacts. Exact replay requires the archived snapshots identified by the manifests. A fresh download of mutable 311 or facility data can differ. The commit proposal contains methodology, code, tests and checksums. The virtual environment, underlying datasets, incident-level exports and credentials are outside its scope.
