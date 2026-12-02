# Standalone 311 data pipeline

For the frozen tract-accessibility candidate, start with the [current single-cohort validation protocol](cohort-validation.md). The approved validation window is December 6–13, 2026, end-exclusive, America/New_York. The development and recovery commands below describe earlier stages.

Install with `python -m pip install -r requirements-pipeline.txt`.
Run regression tests with `python -m unittest discover -s tests -v`.

For a local run from an existing raw or scored 311 CSV:
`python run_pipeline.py --input-csv citypulse_real_311_scored.csv --output output/baseline`

For an API run, set SOCRATA_TOKEN in your shell if available:
`python run_pipeline.py --start 2026-11-01 --end 2026-11-02 --output output/baseline`

The end date is exclusive. If the baseline does not contain every borough, expand the window.
Use a complete representative baseline window before freezing calibration. The maximum row cap fails
rather than silently truncating. The source API may change during pagination; this is not a snapshot.
For subsequent windows, reuse the baseline calibration:
`python run_pipeline.py --start 2026-11-02 --end 2026-11-03 --calibration output/baseline/calibration.json --output output/next`

Outputs: scored CSV, fairness CSV, calibration JSON and run summary. No database write occurs.
Source identifiers, original status and dates are retained. 311 closure time is not proof of repair.
Scores use deterministic proxies with a frozen borough calibration, not measured weather,
facility proximity, or verified CV severity. The weights are prototype assumptions, not validated
underreporting estimates. No model inference is required for formula-generated priority.
The old notebook uses random feature variation; these new scores need independent recalibration.
The priority DIR is descriptive, not proof of equitable repairs. Missing/zero reference rates are unavailable.

Optional staging: first inspect sql/staging.sql and apply to a **separate test project** yourself.
Dry-run: `python sync_supabase.py output/baseline/citypulse_real_311_scored.csv`.
Only after confirming the isolated project and exporting its credentials, add `--apply`.
Upserts target citypulse_311_staging, not Imad's incidents table.
There is no automated scheduler or durable cursor yet: use explicit overlapping date windows and
frozen calibration; re-fetch older windows to catch status changes. Never run concurrent writers
for overlapping windows without deciding which snapshot is authoritative.
No production schema or API contract is changed.

## Shared threshold version

The current scoring version is `311-v2-imad-thresholds-v1`: Medium ≥ 6.63, High ≥ 7.42, Critical ≥ 8.14. These match the inspected backend's fixed manual-report cutoffs. Numeric scores and feature calibration are unchanged; actual urgency still requires validation. Reprocess the existing weekly CSV without fetching the API again:

`python run_pipeline.py --input-csv output/week_test/citypulse_real_311_scored.csv --calibration output/baseline/calibration.json --output output/week_imad`

The new output preserves source_status and uses a separate directory to keep historical outputs. Its input_records count reflects the already-cleaned CSV, not the original API response. Compare scores, identifiers and calibration ID before staging. A one-day baseline is provisional; use a representative window for a future calibration version. Re-run the notebook separately if desired; changed labels or absent classes can affect model training.

## Pothole descriptor correction

Feature version `deterministic-proxy-v2-pothole` recognizes Street Condition / Pothole as severity 4 (rather than 3), with case-insensitive trimmed matching. Other descriptor severities, the complaint calibration, and the shared thresholds remain unchanged. This is a report-based proxy, not measured physical damage. In the user-reported November 1–7 sandbox simulation (2,674 valid rows), the change produced 27 Critical, 297 High, 291 Medium and 2,059 Low. All Critical labels remained in Staten Island; DIR relative to Manhattan became defined but disparity remains. The 0.80 minimum alone does not prove equity. These are simulation results, pending regression validation of the new implementation. The notebook and trained model are not updated by this change.

Reprocess the saved weekly CSV with the same provisional calibration into a new folder:
`python run_pipeline.py --input-csv output/week_imad/citypulse_real_311_scored.csv --calibration output/baseline/calibration.json --output output/week_pothole`

## Offline model comparison (experimental)

Install optional ML dependencies with `python -m pip install --only-binary=:all: -r requirements-ml.txt`. If no compatible wheels exist for your Python, use a separate supported Python environment; do not alter the working pipeline environment by forcing source builds.

`python compare_models.py --train output/baseline_31days/citypulse_real_311_scored.csv --evaluate output/week_calibrated/citypulse_real_311_scored.csv --output output/model_comparison`

Three complaint normalizations (min-max, constant 1, citywide population-weighted ratio) are computed from October alone and frozen for the evaluation. The formula, class-weighted RF and XGBoost are compared using identical features and method-specific formula labels. Missing training classes are reported, not fabricated; a model with only one class is skipped. Metrics compare predictions to formula labels, not real repair urgency. Macro F1 uses classes supported by the evaluation data. The formula is the reference, not an independent classifier. Fairness outputs describe allocations, not proof of equity; class weights are not geographic constraints. The November week has already been explored; reserve a later untouched window for final evaluation. No model files are deployed and no DB writes occur. The existing pipeline and notebook remain unchanged. Outputs include metrics, fairness, confusion, predictions, class distributions and experiment metadata.

## Historical weather experiment (isolated)

`python weather_data.py --input output/week_calibrated/citypulse_real_311_scored.csv --output output/week_weather`

Open-Meteo historical archive (https://open-meteo.com/en/docs/historical-weather-api), explicit ERA5 model, hourly UTC temperature, precipitation and snowfall. Five representative borough coordinates are used, not exact incident locations. ERA5 has coarse spatial resolution and retrospective availability; it is not a real-time feed. JSON responses cached in output/weather_cache. Source times are assumed NYC local; ambiguous fall clock times use the earlier interpretation and nonexistent local times fail explicitly. At the last completed hour at or before creation time, use 24 hourly samples ending at that hour; no later valid-time weather values are used. Missing/incomplete coverage fails rather than silently falling back. Reanalysis may still contain hindsight and cannot establish operational availability at incident time.

Prototype multiplier: 1.0 dry above freezing; 1.1 any precipitation; 1.2 at least 10 mm precipitation in 24h; 1.3 snowfall or freezing temperature; 1.4 temperatures straddling freezing; 1.5 straddling freezing plus snowfall. Apply the highest applicable rule. Precipitation includes snow water equivalent. Thresholds are experimental, not validated road-risk standards. All other features and complaint calibration are retained from the input, and original seasonal scores are preserved in new columns. Output weather_scored.csv, fairness.csv, tier_changes.csv, summary.json. No DB writes. Existing pipeline and model comparison are unchanged; compare_models.py currently recomputes seasonal weather, so do not use it to evaluate enriched data until updated. Check API licensing before commercial use.

## Optional citywide complaint calibration

`--normalization citywide` computes a population-weighted citywide adjusted complaint rate from the baseline, then clips each borough's relative rate to [0,2]. The default for new calibrations remains `minmax`; `neutral` is available for diagnostic ablation. All three use the same shared function as the model comparison. Newly created calibration JSONs store the method, which is included in the fingerprint. Reused legacy calibration JSONs retain their original fingerprints and are interpreted as min-max. Reuse the frozen October calibration rather than fitting on November.

```
python run_pipeline.py --input-csv output/baseline_31days/citypulse_real_311_scored.csv --normalization citywide --output output/baseline_citywide
python run_pipeline.py --input-csv output/week_calibrated/citypulse_real_311_scored.csv --calibration output/baseline_citywide/calibration.json --output output/week_citywide
python weather_data.py --input output/week_citywide/citypulse_real_311_scored.csv --output output/week_weather_citywide
```

The November weather requests should reuse the existing local cache if the input dates and boroughs are unchanged. Expected sandbox result from the manual experiment: 55 Critical, 263 High, 525 Medium, 1,831 Low; all five boroughs have Critical labels and favorable allocation rates range from 9.22% to 14.13%. This is exploratory evidence, not validated urgency or fairness. The weights, risk rules, and other proxies remain unvalidated. Neither the standard pipeline nor model comparison accepts weather-enriched inputs yet, to prevent silently replacing historical weather with seasonal estimates. No production changes.

## Optional severity profile V3

`--severity-profile v3` adds case-insensitive, trimmed exact descriptor overrides: Lamppost Wire Exposed, Wood Pole Wires Exposed, Lamppost Knocked Down and Cave-in = 5; Lamppost Leaning, Fixture/Luminaire Hanging, Sidewalk Collapsed and Plate Condition - Open = 4. V2 remains default. Profile and feature version are exported; complaint calibration fingerprint is independent of severity. These are prototype assumptions, not official hazard scores. Reprocess pre-weather CSVs with the same frozen calibration and apply weather_data.py to the new outputs. Manual week 1 counts Low 1739, Medium 385, High 272, Critical 278; week 2 Low 1682, Medium 424, High 229, Critical 274. All 479 selected reports became High or Critical in these two development weeks, not a guaranteed minimum tier for future incidents. The seasonal-only model comparison supports `--severity-profile v3` but still rejects historical-weather inputs. No emergency flag or production integration introduced. Reserve a fresh holdout.

## Independent hazard review (offline prototype)

Run `python hazard_review.py --input output/week_weather_citywide_v3/weather_scored.csv --output output/week1_review` or use another scored CSV. This adds descriptor-only screening without changing scores, tiers, calibration, weather or model predictions. Four descriptors (exposed wires on lamppost or wood pole, fallen lamppost, cave-in) receive urgent_review; four (leaning pole, hanging fixture, collapsed sidewalk, open plate) receive hazard_review. Other descriptors are no_rule_match or descriptor_missing; neither means safe. The review flags are independent of priority and retain flagged rows even if they are Low or Medium. The queue lists urgent-review reports first, then other matched reports, in creation-time order within each group. All historical reports are retained regardless of source status. This is not a live work queue, emergency dispatch or notification system. No rule verifies actual danger, closure, or required response time. Outputs review_scored.csv, review_queue.csv, review_by_tier.csv and summary.json, written in a separate folder. No database writes, API calls, or production changes. Expected counts on the two V3 development weeks: 210 urgent and 34 other review flags in week 1; 197 urgent and 38 other review flags in week 2. All 479 had High or Critical formula tiers in the prior simulation. Independent hazard validation is still required.

## Geographic impact (experimental, isolated)

`python facility_impact.py --input output/week1_review/review_scored.csv --output output/week1_geoimpact`

Downloads selected NYC Planning FacDB (ji82-xba5) facility records into a frozen local JSON snapshot, by default output/facility_cache/facdb_v1.json. Count checks and unique IDs detect some pagination problems, not all concurrent updates. Cache hash and retrieval time are recorded. To intentionally collect a new snapshot, specify a new --snapshot path; use the same snapshot across comparisons. Schools: public, charter, non-public and special education K-12; health: hospitals and clinics; transport: bus depots/terminals and ports/ferry landings (not comprehensive passenger entrances; some are operational sites); senior: senior services. Counts reflect sites/program records, not necessarily unique buildings. Invalid coordinates are audited; missing entire category fails. Nearest valid record per category across all boroughs is used; Haversine straight-line distance, no route or footfall measurement. Weight 1 school, 1 health, .5 transport, .5 senior; distance factor 1 through 200 m, .5 through 400 m, .25 through 500 m, zero beyond. Rules are unvalidated assumptions. Present-day snapshot may not represent historical facility availability. Replaces only impact; preserves weather, calibration, severity, accessibility and review flags; recalculates score and tier. Numeric priority may decrease even on flagged incidents; review flags remain independent. Outputs impact_scored.csv, facility_audit.csv, fairness.csv, tier_changes.csv, summary.json. Review queues exported by the preceding module retain old tiers; regenerate hazard_review.py from the impact-scored CSV into a separate folder if a refreshed historical review queue is needed. Model comparison does not yet accept enriched features. No deployment or database writes.

### Optional hybrid impact baseline

`facility_impact.py --baseline 1.5` calculates I = B + ((3-B)/3)*I_geo, retaining the same facility snapshot, distance rules and hazard flags. Default B=0 preserves pure geographic scoring. Baseline is finite and in [0,3]; the raw geographic score, baseline, and version are exported. Category contributions describe the raw geographic component before rescaling. Use a pre-impact CSV as input and a new output directory. B=1.5 was selected for further investigation from four exploratory settings on the two development weeks. Expected counts week 1: Critical 412, High 301, Medium 380, Low 1581; week 2: Critical 390, High 294, Medium 406, Low 1519. No flagged reports below High in either development week; all borough DIR values are 0.80 to 1.25. This is not a safety guarantee or evidence of equitable outcomes. It also increases urgent allocations to 1397/5283, versus 1053/5283 with borough impact. Compare repair capacity and validate on a fresh temporal holdout before adoption; no production change.
