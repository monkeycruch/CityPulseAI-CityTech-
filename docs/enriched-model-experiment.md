# CityPulse enriched scoring experiment proposal

**Decision requested:** approve an offline test of how faithfully Random Forest and XGBoost can reproduce the frozen numerical tiers and whether either offers a measurable inference-cost advantage. Checkpoint `12bccf0e644d0809f743c06721c9aa4e9d371ea7` is the specification. The approved December 6–13, 2026 cohort (end-exclusive, America/New_York) is sealed for independent validation of the frozen candidate. This experiment uses two November development weeks.

## What a learned model could add

With the same five features, the formula determines the labels exactly. Its arithmetic is one multiplication and four terms in a sum, followed by rounding and tier assignment. A model can approximate the decision boundaries, but cannot improve on exact formula agreement. All three approaches need the same costly upstream facility, tract and weather inputs. A speed advantage would have to survive an end-to-end or realistically batched comparison. Feature importance alone would add little when the relationship is already explicit.

In a local check, the existing scorer reproduced **5,283 of 5,283 archived scores and tiers**. On the five in-memory feature columns, the public validated batch path took **1.701 ms median and 2.125 ms p95** for all 5,283 rows (five warm-ups, 30 timed calls; input loading and enrichment excluded). That timing describes this workstation and call path. RF and XGBoost timings and fidelity remain unmeasured.

The target is **agreement with formula-generated numerical tiers**. Actual repair urgency would require a separate outcome, such as independently adjudicated inspection findings, with a defined observation window and coverage audit. An independent hazard trigger in the software is still descriptor-derived. Neither that flag nor 311 closure time supplies independent urgency labels.

## Proposed enriched mode

The existing [comparison module](../compare_models.py) rejects inputs with a historical weather version, cleans them down to raw source fields, fits three complaint normalizations on the training records, and calls `engineer_features` on both partitions. Removing the weather guard alone would replace the archived features. The existing formula comparison also copies its generated labels into its prediction array.

After approval, add a separate enriched mode that consumes finalized scored CSVs and cohort manifests. Keep the existing comparison as its own entry path. Reuse the temporal split checks, class order, five-feature list, original estimators and borough reporting. In enriched mode:

1. Require the approved date windows, source hashes and unique IDs. Validate V3 severity, ERA5 weather version, hybrid impact version and baseline 1.5, facility snapshot ID, frozen October citywide method and calibration ID, equal-weight ACS V1 version, reference manifest and scoring version. Verify archived TIGER and ACS fingerprints before constructing inputs.
2. Read round-trip precision for numeric inputs. Assert finite in-range features, preserve original IDs as strings, and require exact score and tier replay with `score_dataframe`. Use the independently computed formula tier as the baseline prediction against the archived V1 tier. Stop on mismatches and report affected IDs. Do not refit calibration, normalize scores, or regenerate features within model fitting.
3. Supply all three methods the same ordered columns: severity, historical weather, hybrid impact, calibrated complaints and tract accessibility. Retain source borough, timestamps, hazard/uncertainty/fallback flags and identifiers for checks and reporting outside the model matrix. Exclude numerical scores, tiers, operational decisions, original scores and tiers, status and closure outcomes from predictors.
4. Produce one aligned prediction per ID per method in a fresh experiment directory. Record input hashes, feature order, class mapping, versions, seed, parameters, timing environment, skipped models and unsupported classes. Leave the frozen engine and production queue untouched.

## Cohorts and recovery

All dates below are NYC creation dates in 2026, with the end exclusive. Pool the three training cohorts for a single fit per estimator. Evaluate once on each development week and then pool paired predictions; do not refit between weeks.

| Role | Window | Desktop status and required work after approval |
|---|---|---|
| Winter training | Jan 1–Jan 16 | Window recorded only. Prefer a provenance-checked laptop extract; otherwise archive a fresh bounded 311 snapshot under a new ID, reconcile raw and cleaned counts, and enrich. |
| Spring training | Mar 1–Mar 16 | Same recovery requirements as winter. Report missing weather or sparse tier support explicitly. |
| October training | Oct 1–Nov 1 | 15,084 raw and 12,847 cleaned records available. The saved base has V3 and citywide complaint scores but still uses the earlier weather, impact and accessibility proxies. Reuse raw records and the existing calibration; build all enriched stages before counting training classes. |
| Development 1 | Nov 1–Nov 8 | 2,674 frozen V1 scored incidents ready. Low / Medium / High / Critical support is 1,619 / 374 / 295 / 386. |
| Development 2 | Nov 8–Nov 15 | 2,609 frozen V1 scored incidents ready. Support is 1,560 / 394 / 279 / 376. |

Recover training data only after design approval. Use the existing cleaner, V3 severity, October calibration by source borough, prior-24-hour ERA5, descriptor screen, frozen facility snapshot with baseline 1.5, 2024 TIGER polygons and prepared ACS tract table. Build each cohort's spatial join, audit exclusions and apply the standalone accessibility scorer with the saved references. Distinguish missing coordinates (unscored, retained for descriptor screening) from missing required tract percentages (scored with flagged neutral 1.0). Reconcile input and output IDs before pooling. Training tier counts are unknown until enrichment. Early base-proxy tier counts cannot substitute for them. [Frozen specification](operational-candidate-v1.json) · [Recovery inventory](../output/recovery_v1/manifest.json)

## Time separation and retrospective limits

- Require every training creation time to precede November 1 and all evaluation creation times to fall in their assigned week. Check duplicates within and across cohorts by 311 ID. Report recurring locations/descriptors and repeated feature vectors as dependence diagnostics. They can reduce apparent generalization even when IDs differ. Preserve the frozen cases and disclose exclusions.
- The October complaint calibration is available before November evaluation. Reusing it for January and March is a deliberate retrospective reconstruction. For October rows the calibration includes the same month's reporting volumes. Describe the task as imitating a specified frozen engine across seasons. Never derive a normalizer, class weight, threshold, early-stopping rule or feature decision from November.
- Weather uses samples ending by the incident hour, but ERA5 reanalysis can be published or revised later. The shared FacDB snapshot was retrieved after the development incidents and cannot establish which facilities existed at incident time. The 2020–2024 ACS survey period, release date and local download date are distinct; establish vintage availability before any as-of-date claim, especially for January. Preserve the same references, boundary file and facility ID throughout.
- Both November weeks already informed development of the scoring engine. Their results measure descriptive development fidelity. The approved December cohort is excluded from training, model selection, timing and inspection. Its separate protocol permits retrieval only after the window ends and the required sources are available. [Validation protocol](cohort-validation.md)

## Models and evaluation

Use fixed settings for this first comparison. The formula uses the shared vectorized implementation, two-decimal numerical score, and inclusive Medium 6.63, High 7.42 and Critical 8.14 cutoffs. RF uses the existing 100 trees, square-root feature sampling and balanced training class weights. XGBoost uses the existing 300 boosting rounds, depth 4, learning rate 0.05, 0.8 row and column subsampling, L1 0.1, L2 1.0 and balanced training sample weights. Use seed 42 and up to two CPU threads for both learners. Record resolved package defaults. The environment currently contains scikit-learn 1.9.1 and XGBoost 3.2.0. Use contiguous XGBoost labels for seen training classes and map predictions back to the fixed four tiers. Skip a learner with fewer than two training classes. Record missing classes without synthesizing observations.

| Measure | Planned reporting |
|---|---|
| Class balance and fidelity | Show counts and shares for every class by training cohort, pooled training, each evaluation week and pooled evaluation. Use the same IDs for all methods. Report exact agreement (accuracy), per-tier precision, recall, F1 and support, plus macro and support-weighted summaries. Fix macro recall/F1 to classes with evaluation support; report the included classes. Mark unsupported denominators explicitly, including precision when no positives are predicted. State how undefined terms affect averages. |
| Critical errors | Full 4×4 confusion matrices with zeros, rows = formula tiers, columns = predictions. Report Critical recall with numerator/denominator, precision, missed Critical IDs and destination tiers, especially Critical predicted below High. A missing training class with positive test support remains visible. |
| Allocation and workload | For each method, week and source borough, publish High and Critical counts, urgent fraction, difference from formula in percentage points and DIR relative to that method's Manhattan rate. Mark unavailable reference ratios. Also report changed tiers, the paired entrants/exits to the urgent set, and the effect of applying the **existing** hazard OR rule to each predicted tier as an offline sensitivity. Keep unscored backlog separate. |
| Stability and uncertainty | Show the two weeks individually alongside pooled results. Stratify disagreements by distance of the archived score to a cutoff, demographic fallback, margin exceeding estimate and source/tract disagreement. Give subgroup denominators. Two observed weeks provide limited evidence of temporal stability. |
| Cost | On identical hardware, measure fit time, peak memory, serialized learner size, cold load time, and warm inference latency (median/p95) and throughput at single-row, 100-row and full-week batch sizes. Use a monotonic high-resolution clock, warm-up, at least 30 repetitions, fixed threads, and the same prebuilt feature rows. Report model-only and complete validated scoring paths separately; time the shared enrichment stage separately. Formula work is linear in rows with constant work per row. Tree inference additionally traverses the fitted trees per row; record actual tree counts/depths including multiclass boosting trees. |

**Decision rule.** Retain direct formula evaluation as the operational reference. With formula-derived labels, perfect replay establishes software fidelity only. A learned surrogate merits further investigation only if it demonstrates a reproducible operational benefit at the relevant batch size, with paired error and workload costs acceptable to the reviewer. If it is slower or less faithful without a compensating benefit, close the surrogate experiment. A claim of superior real-world prioritization requires an independently labeled study.

**Status.** Design and formula replay only. Training-data recovery, modifications to the comparison module, fitting, and RF/XGBoost evaluation await approval.
