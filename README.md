# CityPulse AI

CityPulse AI explores how New York City could prioritize road and sidewalk reports when complaint volume alone gives an incomplete picture. Its deterministic scoring engine combines severity, weather, nearby facilities, complaint history and neighborhood accessibility. The local dashboard lets a reviewer trace a numerical priority back to its inputs and inspect hazard and emergency flags independently.

**November development results.** Across November 1–14, 2026, the pipeline scored 5,283 of 6,156 NYC 311 reports. It retained all 873 exclusions with reasons and unassigned numerical scores. Sixteen excluded reports still triggered hazard review. These counts describe the review workload under the frozen methodology. Actual repair urgency and outcomes require separate evidence.

## Explore the dashboard

1. Select a point on the incident map to see how its score was assembled. Compare the original borough accessibility term with the tract estimate and inspect any fallback.
2. Open the review queue to see which incidents qualify through priority, hazard, or both. Open the exclusions backlog to inspect reports that could not be scored.
3. Compare borough allocation rates, then inspect the provenance view to identify the artifacts behind the figures.

## Run locally

From a fresh checkout, prepare the Windows x64 Python 3.11.9 environment described in the [local demo guide](docs/local-demo.md). Run this command in PowerShell to explore fictional reports and schematic geography from the repository. The sample has its own cohort, provenance and SHA-256 fingerprint.

~~~powershell
.\.venv\Scripts\python.exe -B -m demo_api.main --sample
~~~

For the real November development results, use the default command below with the approved local archives and geospatial dependencies. Startup verifies the archives and stops if any required asset is missing or differs.

~~~powershell
.\.venv\Scripts\python.exe -B -m demo_api.main
~~~

Open [the local dashboard](http://127.0.0.1:8765/). Press Ctrl+C to stop the server.

See the [Render synthetic demo runbook](docs/public-demo-render.md) for the public Docker configuration and rollback procedure.

## Developer entry points

| Area | Where to start |
|---|---|
| Data preparation and deterministic scoring | [Pipeline guide](docs/pipeline-v2.md) and [frozen candidate](docs/operational-candidate-v1.json) |
| Archive verification and read-only FastAPI routes | [Catalog](demo_api/catalog.py) and [API](demo_api/main.py) |
| Dashboard interactions and local map | [Dashboard controller](demo_ui/dashboard.js) and [map renderer](demo_ui/map.js) |
| Regression coverage and project status | [Demo API tests](tests/test_demo_api.py) and [checkpoint handoff](docs/current-status.md) |

The December 6–13, 2026 validation cohort is reserved, from midnight to midnight end-exclusive in America/New_York. Development, model training and demonstrations exclude these records. The [validation protocol](docs/phase1-validation.md) governs acquisition and review. Historical notebook experiments used formula-generated labels. The dashboard serves deterministic results.

## Project credits

Mohammed Imad and Ronny Yeap developed CityPulse AI for CET4973, Intro to Artificial Intelligence, at New York City College of Technology, CUNY, with mentorship from Prof. Benito Mendoza-Garcia. For academic use only.
