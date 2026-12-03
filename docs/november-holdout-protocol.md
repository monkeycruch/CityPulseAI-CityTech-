# Proposed independent temporal holdout

**December 1 review decision.** Available histories could not establish the November cohort's independence. The cohort was left unopened. The [development checkpoint](development-validation-checkpoint.md) records the evidence and proposes December 6–13, 2026, end-exclusive, for prospective reservation. The original processing and evaluation rules follow.

**Reservation:** November 15, 2026 at 00:00 through November 22, 2026 at 00:00, end-exclusive, by 311 creation time in America/New_York. This protocol precedes retrieval and evaluation. The two November development cohorts end immediately before the reservation.

## Independence and scope

The recorded January, March and October windows and both November development windows do not overlap the reservation. The desktop snapshot manifests and development raw creation dates agree. A search of local source, notebooks, documentation and Git history found no development run explicitly using this week. One legacy notebook uses an open-ended query beginning in January 2024. Its saved outputs provide no dated incident inventory establishing which dates a laptop execution saw. The reservation is therefore provisional.

Before fetching, check available laptop run manifests, experiment logs or saved ID/date inventories for prior use in feature selection, calibration, exploratory reporting, training or evaluation. If previous use is established, withdraw the reservation and select an untouched week before viewing outcomes. If provenance remains unresolved, label any later evaluation exploratory. The holdout has not been retrieved, scored or used to select this candidate.

## Locked processing order

1. Verify the SHA-256 hashes in the [candidate freeze](operational-candidate-v1.json), including the scoring modules, calibration file, facility records, TIGER archive, ACS inputs, prepared tract table and references. Verify the facility content ID and the calibration fingerprint in addition to file hashes. Keep the development artifacts read-only. Create a separate snapshot and retain the retrieval time, bounded query, raw bytes or CSV, counts, ID list and hashes. Use the existing four complaint types and stable pagination. Treat truncation, hash mismatch, malformed inputs or incomplete weather as an evaluation failure.
2. Apply the frozen cleaning rules. Reconcile raw rows, duplicate IDs, excluded rows and scored IDs. Check all creation times against the half-open NYC window and IDs against development/training inventories that are available. Investigate overlaps before computing metrics. Apply descriptor screening to excluded rows and retain raw locations, source borough, flags and reasons in a separate manual-review export.
3. Run V3 severity and **reuse** October's frozen citywide complaint calibration by source borough. Retrieve only the historical ERA5 inputs needed for the frozen 24-hour weather method, preserving the request parameters, response hashes and cache. The preceding day's weather is required for the first incident hours. Apply the frozen descriptor rules and the existing facility snapshot with hybrid impact baseline 1.5. A missing facility cache stops the run before the facility loader can fetch a replacement.
4. Use the frozen 2024 TIGER NYC polygons and prepared ACS table with the existing point-in-polygon matching function. Audit ambiguous, unmatched and source-borough disagreements. Preserve every retained incident. Apply the frozen equal-weight formula via the standalone single-input path with the saved references. Keep the original borough score and tier for paired comparison. Missing required percentages receive the flagged neutral fallback. Retain uncertainty flags and the source borough.
5. Apply the independent operational OR rule once to the primary equal-weight output. Preserve the numerical tier, score, reason and emergency-review flag. Archive all row-level outputs, metrics, manifests and execution versions under a new holdout identifier.

## Prespecified evaluation

| Question | Output and denominator |
|---|---|
| How much raw demand is represented? | Raw, retained and excluded counts by borough, complaint type and descriptor. Summarize missing, malformed or out-of-range coordinates and disagreements. Count flagged and emergency-review exclusions separately. |
| How did scores and workload move? | Pair by unique incident ID. Compare original borough scoring with frozen V1 using the full four-tier transition matrix, score changes, High and Critical counts and percentages, cap counts and neutral fallbacks. Use eligible scored incidents as denominator. |
| Who enters human review? | Report the union and its three disjoint reasons, emergency-review subset, numerical tiers of hazard-only additions and excluded-screening workload separately. Require 100% inclusion of scored High/Critical and scored hazard flags, no duplicate queue IDs and exact preservation of scores, tiers and incoming flags. |
| How do allocations vary? | Publish denominators, numerical urgent rates and DIR by **source** borough against Manhattan in the same holdout. Show operational-review rates separately. Use full precision to classify the descriptive 0.80 threshold. A zero or missing reference gives an unavailable ratio. |
| How sensitive are the findings? | Repeat the fixed margin-minus and margin-plus scenarios clipped to [0,100], and the neutral-on-disagreement sensitivity. Report changed tiers, urgent workload and flagged cases. All use the frozen citywide references. |

Compare the holdout descriptively with both individual development weeks. The 1,340 operational reviews and 479 descriptor flags are development findings, not target counts. No fairness target, workload target or observed holdout outcome changes the frozen weights, cap, fallback, references, thresholds or review rules. Record unexpected findings for subsequent investigation. Any revised candidate requires separate development and a new untouched validation window. A single week cannot validate repair urgency, individual disability, staffing capacity, or equitable outcomes.
