# CityPulse tract accessibility V1 — development comparison

**Review finding.** Across the 5,283 incidents in the two November 2026 development weeks, the approved equal-weight formula moved 287 incidents up at least one tier and 470 down. High or Critical workload fell from 1,397 to 1,336. Four of the 479 independently hazard-flagged incidents moved to Medium. The Bronx had the lowest pooled equal-weight urgent allocation ratio relative to Manhattan, **0.7996**, with a substantial difference between weeks.

## Design and frozen reference

The experiment uses `acs2024-tract-relative-v1` with the prepared `recovery_v1` snapshot. Each unique 311 incident appears once in each configuration. Week 1 covers November 1–7 inclusive (2,674 incidents), week 2 November 8–14 inclusive (2,609). The baseline is the existing borough accessibility score with V3 severity, historical ERA5 weather, hybrid facility impact baseline 1.5, and frozen October citywide complaint calibration.

The citywide references use unique NYC tracts. For each indicator we divide its summed ACS numerator by its summed eligible denominator and multiply by 100. The reference file saves the integer totals, unrounded percentages, input hashes, calibration ID and facility snapshot ID. Every incident and sensitivity run uses the same references. [Frozen inputs](../output/accessibility_v1/references.json) · [Indicator extraction and margins](tract-preparation.md)

| Indicator | Numerator | Denominator | Reference (%) |
|---|---:|---:|---:|
| Residents age 65+ | 1,404,296 | 8,483,844 total residents | 16.552591018882477 |
| Residents with a disability | 1,046,747 | 8,429,077 civilian noninstitutionalized residents | 12.418287316630279 |

For equal weight, accessibility is the smaller of 2 and the mean of the two tract-to-city percentage ratios. We cap once, after averaging. For age-only and disability-only, we cap the selected ratio at 2. A missing required estimate gives accessibility 1.0 and sets a fallback flag. An observed zero remains zero. Neutral-all assigns 1.0 by design. The demographic values describe tract populations and support no inference about a particular reporter or resident.

Only accessibility enters the shared priority scorer as a changed input. It rounds the total to two decimals before applying Medium ≥ 6.63, High ≥ 7.42 and Critical ≥ 8.14. The scored export saves the original accessibility, priority score and tier alongside the new values. It also retains both percentages, their derived percentage-point margins, per-indicator flags for margins exceeding estimates, and the independent hazard flags. An unknown uncertainty flag stays missing. [Primary scored incidents](../output/accessibility_v1/accessibility_scored.csv)

## Workload and paired changes

All percentages in the table use 5,283 incidents. Changes are relative to each incident's original hybrid score and tier. The cap and fallback columns count incidents.

| Configuration | Mean accessibility | At cap | Fallback | High | Critical | High + Critical | Tiers up / down | Flagged below High |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Borough | 1.054 | 0 | 0 | 595 (11.26%) | 802 (15.18%) | 1,397 (26.44%) | 0 / 0 | 0 |
| Neutral-all | 1.000 | 0 | 0 | 624 (11.81%) | 775 (14.67%) | 1,399 (26.48%) | 72 / 146 | 0 |
| Age-only | 1.017 | 175 | 91 | 606 (11.47%) | 798 (15.11%) | 1,404 (26.58%) | 477 / 489 | 3 |
| Disability-only | 0.922 | 170 | 95 | 517 (9.79%) | 745 (14.10%) | 1,262 (23.89%) | 263 / 622 | 6 |
| Equal weight | 0.979 | 71 | 95 | 574 (10.87%) | 762 (14.42%) | 1,336 (25.29%) | 287 / 470 | 4 |

Equal weight raised 1,985 rounded priority scores, lowered 3,218, and left 80 equal. Its mean change was −0.075 points, ranging from −1.10 to +1.10. Of the 757 tier changes, **102 incidents entered High or Critical and 163 left**. Week 1 had 681 urgent incidents (25.47%, down from 713), with 44 fallbacks and 35 scores at the cap. Week 2 had 655 (25.11%, down from 684), with 51 fallbacks and 36 at the cap. For age-only the fallback counts were 41 and 50. Four incidents across the two weeks had an age estimate and lacked a disability estimate. [Workloads and score deltas by week](../output/accessibility_v1/workloads.csv) · [All paired comparisons](../output/accessibility_v1/paired_changes.csv)

### Tier transitions

Rows are original borough tiers. Columns are equal-weight tiers. The matrix includes unchanged tiers and zero cells.

| From / to | Low | Medium | High | Critical |
|---|---:|---:|---:|---:|
| Low | 2,981 | 116 | 3 | 0 |
| Medium | 197 | 490 | 96 | 3 |
| High | 1 | 160 | 365 | 69 |
| Critical | 0 | 2 | 110 | 690 |

The matrix export contains all ten configuration pairs, plus sensitivity comparisons, for each week and both weeks pooled. The paired file identifies every incident by its original 311 unique key. [Complete transition matrices](../output/accessibility_v1/tier_transitions.csv) · [Incident-level comparisons](../output/accessibility_v1/paired_incidents.csv)

### Independently flagged incidents

All four flagged incidents that fell below High under equal weighting landed in Medium. Their descriptor review flags remain active.

| 311 ID | Week | Source borough | Descriptor | Original → equal-weight score |
|---|---:|---|---|---:|
| 70989911 | 1 | Queens | Fixture/Luminaire Hanging | 7.47 → 7.15 |
| 70978886 | 1 | Queens | Fixture/Luminaire Hanging | 7.47 → 7.15 |
| 71070264 | 2 | Manhattan | Sidewalk Collapsed | 8.15 → 7.39 |
| 71080867 | 2 | Queens | Sidewalk Collapsed | 7.47 → 7.06 |

## Source borough comparisons

Allocation rate is the share of a source borough's incidents assigned High or Critical. DIR divides that rate by Manhattan's rate for the same configuration and period. The pooled ratios use pooled counts. These metrics describe priority allocations among retained reports. They do not measure repairs or establish equitable outcomes.

| Borough | Incidents | Equal-weight mean | Median [25th, 75th] | Range | At cap | Fallback | Urgent rate | DIR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Bronx | 739 | 1.157 | 1.068 [0.898, 1.362] | 0.521–2 | 21 | 19 | 21.52% | 0.7996 |
| Brooklyn | 1,630 | 0.921 | 0.900 [0.673, 1.139] | 0–2 | 30 | 32 | 24.29% | 0.9029 |
| Manhattan | 996 | 0.936 | 0.930 [0.638, 1.212] | 0–2 | 13 | 18 | 26.91% | 1.0000 |
| Queens | 1,363 | 0.977 | 0.962 [0.754, 1.174] | 0–2 | 6 | 18 | 27.59% | 1.0252 |
| Staten Island | 555 | 0.996 | 0.937 [0.843, 1.130] | 0.480–2 | 1 | 8 | 24.68% | 0.9174 |

The Bronx pooled ratio falls below 0.80 before rounding. Its equal-weight DIR was **0.7443 in week 1** and **0.8564 in week 2**. Bronx rates were 20.88% and 22.06%, while Manhattan rates were 28.06% and 25.75%. The formula and reference values were fixed before the comparison. The accompanying borough table gives counts, rates, DIR, score distributions, cap counts, fallback counts and flagged outcomes for every configuration and period. [Borough statistics](../output/accessibility_v1/borough_statistics.csv)

## Sensitivity and coverage

**Coordinate disagreements.** All eight source-versus-tract borough disagreements used the coordinate tract in the primary analysis. The source borough determined complaint calibration and reporting groups throughout. Assigning neutral accessibility only to those eight changed all eight scores and moved one incident from High to Medium. Total urgent workload became **1,335 (25.27%)** and the number of flagged incidents below High remained four. This sensitivity has its own flag, separate from missing-estimate fallback.

**Sampling uncertainty.** For each active indicator we subtracted or added its prepared percentage margin, clipped the resulting tract percentage to [0, 100], and repeated scoring with the frozen citywide references. Equal weight moves both indicators in the same direction. These are deterministic stress scenarios. The margins do not supply a joint confidence interval or probabilities for the scenarios. A required missing estimate retains the neutral fallback in both scenarios. An available estimate without a margin leaves its endpoint unavailable. All 5,283 incidents had evaluable endpoints or defined fallbacks in this snapshot.

| Configuration | Urgent at lower inputs | Urgent at point estimates | Urgent at upper inputs | Flagged below High, lower / point / upper |
|---|---:|---:|---:|---:|
| Age-only | 1,163 (22.01%) | 1,404 (26.58%) | 1,648 (31.19%) | 14 / 3 / 0 |
| Disability-only | 1,004 (19.00%) | 1,262 (23.89%) | 1,537 (29.09%) | 16 / 6 / 3 |
| Equal weight | 1,079 (20.42%) | 1,336 (25.29%) | 1,636 (30.97%) | 11 / 4 / 3 |

The age margin exceeded its estimate for 79 incidents and the disability margin for 106. At least one flag applied to 129 distinct incidents. Relative to equal-weight point estimates, the lower inputs moved 711 incidents down a tier or more and the upper inputs moved 811 up.

**Coordinate exclusions.** Of 6,156 raw reports, 873 (14.18%) had unusable coordinates and were excluded upstream, 437 in week 1 and 436 in week 2. All 5,283 retained reports were included in all five comparisons. The missing-coordinate group is unevenly distributed.

| Raw source borough | Excluded / raw | Excluded share |
|---|---:|---:|
| Bronx | 111 / 850 | 13.06% |
| Brooklyn | 190 / 1,820 | 10.44% |
| Manhattan | 110 / 1,106 | 9.95% |
| Queens | 405 / 1,768 | 22.91% |
| Staten Island | 44 / 599 | 7.35% |
| Unspecified | 13 / 13 | 100.00% |

Street Condition lost 676 of 2,597 reports (26.03%), Street Light Condition 194 of 2,412 (8.04%), and Sidewalk Condition 3 of 1,147 (0.26%). Queens Street Condition alone accounted for 356 exclusions among 946 raw reports (37.63%). Borough DIR and workload findings apply to incidents that survived this selection. [Exclusions by week, borough, complaint and their intersection](../output/accessibility_v1/coordinate_exclusions.csv)

## Reproduction and verification

From the sandbox root, with a fresh output directory:

```powershell
.\.venv\Scripts\python.exe -B accessibility_data.py --preparation output/preparation --output output/accessibility_v1_replay
.\.venv\Scripts\python.exe -B accessibility_data.py --input output/preparation/week1_development.csv --references output/accessibility_v1/references.json --output output/accessibility_week1_replay
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

Both command-line paths ran successfully. The comparison replay produced byte-identical outputs. An independent check recomputed the five configurations by unique ID, compared every transition cell, and verified that each original input column is recoverable in the primary export. **42 tests passed**, including seven new accessibility tests. Both weeks remain development data. An independent temporal holdout remains reserved for later validation. No model retraining or operational rollout was part of this experiment.
