# Local CityPulse dashboard

## Portable synthetic demonstration

On Windows x64, create a project environment using Python 3.11.9 (`py -3.11 -m venv .venv`). Prepare it with the hash-locked demo dependencies in [Dependencies](#dependencies). For this mode, the demo lock suffices. From the repository root run:

```powershell
.\.venv\Scripts\python.exe -B -m demo_api.main --sample
```

Open http://127.0.0.1:8765/. The five hand-authored records illustrate numerical priority, independent hazard and emergency flags, a neutral accessibility fallback and an exclusion with unassigned score and tier. The rectangles on the map are schematic. The reports, dates and allocation figures are fictional. The server verifies the bundled sample JSON against its own SHA-256 pin. The UI labels each view, the API advertises only the `sample` cohort, and its provenance endpoint identifies the sample bundle. Every response identifies its source in `X-CityPulse-Data-Kind`.

## Verified November demonstration (default)

Run from the sandbox root on Windows x64 with the project Python 3.11.9 environment. The default server listens on **127.0.0.1:8765**. Open **http://127.0.0.1:8765/**. Use Ctrl+C to stop a foreground run.

```powershell
.\.venv\Scripts\python.exe -B -m demo_api.main
```

The catalog reads two approved November 2026 snapshots into memory at startup. The combined view consists of their disjoint incident IDs and published pooled evaluation. Scores, tiers, flags and borough allocation results come directly from the archived ledgers and metrics. The inspector multiplies the recorded severity and weather to display that term of the formula. Scored and original numerical priorities are read from the archive.

## Required local assets

| Directory under `output/` | Verification at startup |
|---|---|
| `validated_development_v1/week1` and `week2` | Independently pinned summary digests, all four ledger hashes per run, exact review membership and unique incident IDs. |
| `phase1_review/november` | Pinned evaluation manifest `8dd22a58765e4f1d6cacd7457553bcd03dc8924177a602017fe92d491b080f4a`, all seven outputs, and agreement with the two summaries. |
| `census_cache/tl_2024_36_tract.zip` | Frozen 2024 TIGER/Line archive digest. The display filters to the five NYC counties and tracts with land. Simplification affects drawing only. |

Keep the archived bytes alongside the checkout. Missing or mismatched files stop startup. Assets, captured screenshots and runtime logs belong under the ignored output directory. No acquisition, calibration, model loading, database connection, map tile server or externally hosted frontend asset is part of the application.

## Dependencies

The Windows x64 CPython 3.11 lock records 17 direct and transitive versions and the resolver's wheel SHA-256 for each. The four direct dependencies are FastAPI 0.165.0, Uvicorn 0.55.0, Pydantic 2.14.4 and HTTPX 0.29.0. Resolution constrained every package present in the original environment. Installation added 15 packages, reused certifi and idna, and preserved all 23 pre-existing versions. The HTTPX tests use its in-process ASGI transport. [Hash-pinned wheel lock](../requirements-demo.lock)

For reconstruction in an equivalent project environment:

```powershell
.\.venv\Scripts\python.exe -m pip --isolated --require-virtualenv install --only-binary=:all: --require-hashes -r requirements-demo.lock
.\.venv\Scripts\python.exe -m pip check
```

## Read-only API

All API routes use GET under `/api/v1`. The allowed cohort identifiers are `week1`, `week2` and `combined`. The week boundaries are November 1–8 and November 8–15, end-exclusive in America/New_York. The selector displays inclusive calendar days.

| Path | Returned data |
|---|---|
| `/cohorts` | Cohort identifiers and historical context. |
| `/cohorts/{cohort}/incidents` and `/incidents/{key}` under the cohort | Paginated incident index or one original string ID. |
| `/cohorts/{cohort}/incidents/{key}/score` | Archived features, candidate and original scores and tiers, tract percentages and margins, source/tract mismatch, fallback, flags, reasons and feature identities. Unscored numerical fields are JSON null. |
| `/cohorts/{cohort}/reviews` | Scored operational reviews, with numerical and hazard triggers. |
| `/cohorts/{cohort}/exclusions` | Full unscored backlog. Use `hazard=true` for its hazard-flagged subset. |
| `/cohorts/{cohort}/metrics` and `/allocation` under the cohort | Published workload, tier, sensitivity and coverage results, or source-borough rates and exact DIR fractions. |
| `/cohorts/{cohort}/provenance` | Source and evaluation fingerprints, references, freeze identity, cohort windows and ledger hashes. |
| `/geography` and `/cohorts/{cohort}/map` | Local tract GeoJSON and paginated incident-point GeoJSON. Each point carries its 311 ID and recorded coordinates. Unlocated exclusions are counted separately. |

Lists accept `limit` (1–1,000), `cursor`, `tier` and `hazard`. Follow `next_cursor` until null. Cursors are authenticated and bound to the cohort, endpoint and filters. Restarting the single-process server invalidates outstanding cursors. Invalid selectors, IDs, filters and cursors receive 4xx responses. No client selects a filesystem path. The local UI builds source text with DOM text nodes, and a same-origin content security policy applies throughout.

## Verification

The review queue combines a trigger filter (priority only, hazard only, or both) with emergency-review status. Applying or clearing a selection returns to page one. Previous and Next remain disabled while a page request is pending.

The incident index searches the original 311 ID or descriptor by substring (case-insensitive). Apply combines source borough, tier (including Unscored), exclusive review trigger, emergency flag and inclusive candidate score bounds. A score bound excludes null scores. The corresponding API parameters are `q`, `borough`, `tier`, `trigger`, `emergency`, `min_score` and `max_score`. Use `sort` values `score_desc` (default), `score_asc`, `id_asc` or `id_desc`. Score sorts place unscored records last and break ties by ascending original string ID. Cursors require the same selection, page size and sort order.

On another Windows x64 computer, restore the verified archive directories above and prepare the project Python 3.11.9 environment with the core, geospatial and locked demo dependencies. For the headless checks, put Node.js 22 or newer on PATH and use a local desktop installation of Google Chrome under Program Files or Microsoft Edge under Program Files (x86). The test discovers the executable through the Windows environment. It uses Node built-ins and the browser's DevTools protocol; it requires no npm packages, WebDriver download or Node dependency directory.

Start the verified November server in one PowerShell window. From the repository root in a second window, run the commands below. For synthetic browser acceptance, start the server with `--sample` and run `node tests/demo_browser.mjs --sample`. The browser uses loopback and an ephemeral local debugging port. It writes four November PNGs and two sample PNGs under `output/demo_review/`. The browser check rejects page requests outside the demo origin and disables external hostname resolution. The Node helper rejects HTTP redirects on its local fetches.

```powershell
$env:TMPDIR = (Resolve-Path output).Path
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
# With the server running, exercise the installed Chrome or Edge locally using Node 22+.
node tests/demo_browser.mjs
```

**Synthetic checks.** `SyntheticDemoTests` use temporary files and fabricated fields to exercise hash failures, unavailable-DIR reason codes and excluded-record nulls. Run these alone with `-m unittest discover -s tests -p test_demo_api.py -k SyntheticDemoTests`. The Phase 1 reservation and credential tests inject clocks and transports.

**Archive-dependent checks.** `ArchivedDemoTests` require the local November artifacts and boundaries. They cover pooled and per-week workloads, exact allocation, every paginated map and queue ID, allowlists, invalid cursors, path traversal, read-only behavior and catalog rejection after simulated hash corruption. The full suite also includes earlier archive-dependent replay, acquisition-weather and evaluation tests; a source-only clone cannot run the entire acceptance suite.

**Browser checks.** A fresh browser profile exercises the actual locally served dashboard, intercepts requests outside loopback, checks cohort switching, map filters/selection/zoom, pagination, unscored hazard details, exact DIR and provenance, and renders fixture markup as literal descriptor text. Desktop overview, queue, allocation and narrow-screen screenshots are written to `output/demo_review/`.

## Interpretation and outstanding validation

The accepted combined counts are 6,156 raw reports, 5,283 scored incidents, 873 excluded reports, 1,336 numerical High/Critical incidents, 1,340 scored operational reviews and 16 additional unscored hazard reviews. The union contains 1,356 triggered reviews. There are 495 hazard flags and 421 emergency-review flags across both paths.

Bronx urgent allocation is 159/739 against Manhattan's 268/996. The exact ratio is 39591/49513 (approximately 0.79960818), below 0.80. The API exposes the archive classification. When a DIR is unavailable it returns a reason in reference-first order: `no_manhattan_scored_incidents`, `zero_manhattan_urgent_rate`, or `no_borough_scored_incidents`.

These historical development outputs describe allocation under the frozen formula. They do not establish individual disability, actual repair urgency or live deployment performance. Before any separately authorized December acquisition, verify the live Socrata cursor query using an appropriate unreserved source and obtain independent human review of provider-availability evidence. This demonstration does not inspect the reserved cohort.
