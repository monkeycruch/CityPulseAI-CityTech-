# CityPulse AI architecture

CityPulse separates offline research scoring from dashboard serving. The dashboard reads a verified catalog at startup and exposes it through a read-only, same-origin FastAPI API. The public Docker service loads only the bundled fictional catalog.

```mermaid
flowchart TB
    subgraph Offline["Offline research and review"]
        Sources["NYC 311 snapshots and archived reference inputs"] --> Prepare["Validate and enrich reports"]
        Prepare --> Score["Apply frozen deterministic scoring to eligible reports"]
        Prepare --> Exclude["Retain exclusions with null score and tier"]
        Prepare --> Flags["Apply independent hazard and emergency review rules"]
        Score --> Archive["November ledgers, evaluation and provenance"]
        Exclude --> Archive
        Flags --> Archive
    end
    subgraph Local["Local dashboard modes"]
        Archive --> Verified["Verify archive hashes and load the catalog"]
        Geography["Pinned local TIGER/Line geometry"] --> Verified
        Verified --> LocalAPI["Loopback FastAPI · November mode"]
        Sample["Five fictional reports and schematic geography"] --> LocalSample["Loopback FastAPI · sample mode"]
        LocalAPI --> LocalUI["Local browser dashboard"]
        LocalSample --> LocalUI
    end
    subgraph Public["Public synthetic deployment"]
        Image["Allowlisted Docker image · verified sample bundle"]
        Image --> PublicAPI["Synthetic-only FastAPI · Render HTTPS"]
        PublicAPI --> PublicUI["Public browser dashboard"]
    end
    Sample --> Image
```

| Component | Responsibility |
|---|---|
| Offline pipeline | Validate reports, compute eligible scores with the frozen candidate, and preserve independent review flags for both scored and excluded reports. [Validation protocol](cohort-validation.md) · [Frozen candidate](operational-candidate-v1.json) |
| November catalog | Verify both November development archives, the combined evaluation and pinned TIGER geometry before serving. [Catalog implementation](../demo_api/catalog.py) · [Required assets](local-demo.md#required-local-assets) |
| Synthetic catalog | Verify a separate SHA-256 pin for five fictional reports and schematic geography. Local sample mode and the public Docker entry point share this catalog. [Sample catalog](../demo_api/sample.py) · [Dockerfile](../Dockerfile) |
| API and dashboard | Serve incident details, review queues, exclusions, allocation and provenance. The browser uses local UI assets and map geometry. [API routes](../demo_api/routes.py) · [Dashboard controller](../demo_ui/dashboard.js) |

The public image contains the synthetic catalog, API, UI, and locked runtime dependencies. Its health endpoint is `/healthz`, and its cohort API exposes only `sample`. [Deployment verification](public-demo-render.md)
