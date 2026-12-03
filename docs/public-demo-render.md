# Deploy the public CityPulse synthetic demo on Render

The public Docker entry point serves five fictional reports and schematic geography from a SHA-256-verified bundle. The [Dockerfile](../Dockerfile) and [build context allowlist](../.dockerignore) define the image inputs. The service needs no database, credentials, persistent disk, or live data provider. Use the [local demo guide](local-demo.md) to review the November archives.

On December 2, 2026, Render successfully built and deployed checkpoint nine, `8183f948870817dbbf58768ceb6c214a6ec82b88`. The operator verified the synthetic-only public endpoints and sample provenance. Auto-Deploy remains off. [Live synthetic demo](https://citypulse-ai-demo.onrender.com/) · [Deployment evidence](current-status.md)

The source-only public app passed local desktop and mobile checks. The separate local Docker image build and non-root container smoke test remain outstanding. Creating a service with its first deploy, manually deploying a revision, and rolling back each initiate a Render deploy.

## Verify the image locally

After approval for the base image download and package installation, build for Linux x86-64 and publish the test port to loopback. The image runs as UID/GID `10001:10001`.

```powershell
docker build --platform linux/amd64 --tag citypulse-synthetic .
docker run --rm --publish 127.0.0.1:8765:10000 --env CITYPULSE_PUBLIC_HOST=127.0.0.1 --env PORT=10000 citypulse-synthetic
```

In a second terminal, run the smoke checks and compare the results with the table.

```powershell
curl.exe -i http://127.0.0.1:8765/healthz
curl.exe -i http://127.0.0.1:8765/api/v1/cohorts
curl.exe -i http://127.0.0.1:8765/api/v1/cohorts/sample/provenance
foreach ($cohort in 'week1', 'week2', 'combined') {
    curl.exe -i "http://127.0.0.1:8765/api/v1/cohorts/$cohort/metrics"
}
curl.exe -i -H 'Host: unexpected.example' http://127.0.0.1:8765/healthz
node tests/demo_browser.mjs --sample
```

| Check | Expected result |
|---|---|
| Health | HTTP `200` and `{"status":"ok"}` |
| Cohort list | HTTP `200`, `X-CityPulse-Data-Kind: synthetic` and `sample` as the only cohort |
| Provenance | HTTP `200`, synthetic data kind, and the digest pinned in [sample.py](../demo_api/sample.py) |
| November routes | HTTP `404` for each of the three cohort IDs |
| Unexpected host | HTTP `400` |
| Browser acceptance | Fictional labeling in every view, desktop and mobile checks, and zero external page requests. [Browser prerequisites](local-demo.md#verification) |

Press Ctrl+C in the first terminal to stop the test container.

## Configure Render after deployment approval

| Setting | Value |
|---|---|
| Service type and runtime | Free Web Service with Docker |
| Source | Branch containing the approved revision. For an initial deploy, verify the linked branch points at the approved SHA. For an existing service, select **Deploy a specific commit**. |
| Root and Dockerfile | Repository root and `./Dockerfile`. Leave Docker Command blank to run `python -m demo_api.public` from the image. |
| Auto-Deploy | **Off** |
| HTTP health check | `/healthz` |
| Host and port | Use the assigned `onrender.com` hostname and Render's `PORT`. The app validates requests against `RENDER_EXTERNAL_HOSTNAME` unless an intentional `CITYPULSE_PUBLIC_HOST` override is set. A verified custom domain changes the Host header Render sends to health checks. |

[Docker on Render](https://render.com/docs/docker) · [Manual deploys and auto-deploy settings](https://render.com/docs/deploys) · [Health checks](https://render.com/docs/health-checks) · [Default environment variables](https://render.com/docs/environment-variables)

## Verify the deployed revision

1. Record the deployed SHA from the Render Deploys page and compare it with the approved SHA.
2. Repeat the health, cohort, provenance and November-route checks over HTTPS on the assigned hostname. Open the dashboard and confirm that Overview, Review Queue and Provenance display the synthetic data label.
3. Record the verified URL, SHA, time and check results. Free instances can spin down after inactivity. Reload the dashboard after a restart to refresh pagination cursors. [Free service behavior](https://render.com/docs/free)

The app uses one worker, caps simultaneous connections or tasks at 32, and sets a five-second keep-alive timeout. Request targets are limited to 2 KiB, headers to 16 KiB, and requests with bodies are rejected.

## Roll back or take the demo offline

If synthetic isolation fails, suspend the service and confirm it is offline. For other deployment failures, use the **Deploys** page to roll back to a retained, previously verified synthetic artifact after approval. Confirm the target revision, keep Auto-Deploy off and repeat the HTTPS checks. If no verified artifact is available, suspend the service and resume after a corrected, approved revision passes verification. [Render rollbacks](https://render.com/docs/rollbacks)
