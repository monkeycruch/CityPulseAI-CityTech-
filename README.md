# CityPulse AI

CityPulse AI is a City Tech research prototype for reviewing New York City road and sidewalk reports. A deterministic scoring engine combines reported severity, weather, nearby facilities, complaint history and neighborhood accessibility. A read-only dashboard shows how each score was assembled and surfaces independent hazard and emergency flags.

**[Open the live synthetic dashboard](https://citypulse-ai-demo.onrender.com/)**

[Portfolio case study](docs/portfolio.md) · [Architecture](docs/architecture.md) · [Local setup](docs/local-demo.md) · [Render deployment guide](docs/public-demo-render.md)

**November development results.** Across November 1–14, 2026, the pipeline scored 5,283 of 6,156 NYC 311 reports. It retained all 873 exclusions with reasons and unassigned numerical scores. Sixteen excluded reports still triggered hazard review. These counts describe the review workload under the frozen methodology. Actual repair urgency and outcomes require separate evidence.

## Explore the dashboard

![CityPulse desktop dashboard showing a synthetic incident on a schematic map and its score breakdown](docs/images/synthetic-overview.png)

The screenshot uses fictional reports and schematic geography. The [case study](docs/portfolio.md#dashboard-gallery) also shows the mobile dashboard and the exclusions inspector.

1. Select a point on the incident map to see the score inputs. Compare the original borough accessibility term with the tract estimate and inspect any fallback.
2. Open the review queue to see which incidents qualify through priority, hazard, or both. The exclusions backlog preserves unscored reports, their exclusion reasons and any review flags.
3. Compare source-borough allocation rates and use the provenance view to identify the artifacts behind the figures.

## Run locally

Use the Windows x64 Python 3.11.9 environment and hash-locked demo dependencies described in the [local demo guide](docs/local-demo.md). From the repository root, run the following PowerShell command to explore five fictional reports and schematic geography.

~~~powershell
.\.venv\Scripts\python.exe -B -m demo_api.main --sample
~~~

For the real November development results, use the default command below with the approved local archives and geospatial dependencies. Startup verifies the archives and stops if any required asset is missing or differs.

~~~powershell
.\.venv\Scripts\python.exe -B -m demo_api.main
~~~

Open [the local dashboard](http://127.0.0.1:8765/). Press Ctrl+C to stop the server.

The [Render runbook](docs/public-demo-render.md) records the deployed revision and verification steps for future releases.

## Developer entry points

| Area | Where to start |
|---|---|
| Data preparation and deterministic scoring | [Pipeline guide](docs/pipeline-v2.md) and [frozen candidate](docs/operational-candidate-v1.json) |
| Archive verification and read-only FastAPI routes | [Catalog](demo_api/catalog.py) and [API](demo_api/main.py) |
| Dashboard interactions and local map | [Dashboard controller](demo_ui/dashboard.js) and [map renderer](demo_ui/map.js) |
| Regression coverage and project status | [Demo API tests](tests/test_demo_api.py) and [checkpoint handoff](docs/current-status.md) |

The reserved validation window runs from December 6 at 00:00 through December 13 at 00:00, 2026, end-exclusive, America/New_York. Development, training and demonstrations exclude these records. The [validation protocol](docs/phase1-validation.md) governs acquisition and review. Historical notebook experiments used formula-generated labels. The dashboard serves deterministic results.

## Project credits

Mohammed Imad and Ronny Yeap developed CityPulse AI for CET4973, Intro to Artificial Intelligence, at New York City College of Technology, CUNY, with mentorship from Prof. Benito Mendoza-Garcia. For academic use only.

Ronny's later contributions include the standalone NYC 311 pipeline, offline evaluation and verification, and the read-only FastAPI dashboard and portable synthetic demo. The [portfolio case study](docs/portfolio.md#team-and-individual-contributions) links to the implementation history.
