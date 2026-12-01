# Standalone 311 data pipeline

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
