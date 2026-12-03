# Public synthetic demo on Render

The public Docker entry point serves five fictional reports and schematic geography from the bundled, SHA-256-verified sample. The build context and image use explicit allowlists for the API, sample, UI and Linux runtime lock. Keep local archives, research inputs, credentials and service integrations outside the deployment. For the local November demo, follow the [local demo guide](local-demo.md).

## Verify the image locally

After approval for the base image download and package installation, build for Linux x86-64 and publish the test port to loopback. The image runs as UID/GID `10001:10001`.

```powershell
docker build --platform linux/amd64 --tag citypulse-synthetic .
docker run --rm --publish 127.0.0.1:8765:10000 --env CITYPULSE_PUBLIC_HOST=127.0.0.1 --env PORT=10000 citypulse-synthetic
```

In a second terminal, verify that these requests return `200`, `200`, `404` and `400`, respectively. The cohort list must contain only `sample`.

```powershell
curl.exe -i http://127.0.0.1:8765/healthz
curl.exe -i http://127.0.0.1:8765/api/v1/cohorts
curl.exe -i http://127.0.0.1:8765/api/v1/cohorts/week1/metrics
curl.exe -i -H 'Host: unexpected.example' http://127.0.0.1:8765/healthz
node tests/demo_browser.mjs --sample
```

## Configure the service after deployment approval

1. Use a Free Docker Web Service sourced from the approved revision. Use the repository root for the build context, `./Dockerfile` for the Dockerfile, and leave Docker Command blank. Keep automatic deploys disabled. [Docker on Render](https://render.com/docs/docker)
2. Keep Render's assigned `onrender.com` hostname and set the HTTP health check path to `/healthz`. The app uses `RENDER_EXTERNAL_HOSTNAME` by default, validates the host on every routed request and binds to Render's `PORT`. Use `CITYPULSE_PUBLIC_HOST` only for an intentional hostname override. Render uses a verified custom domain for its health checks when one is present. Use the Render HTTPS URL. [Health checks](https://render.com/docs/health-checks) · [Default environment variables](https://render.com/docs/environment-variables)
3. Confirm that the deployed revision matches the approved revision. Over HTTPS, verify `/healthz`, the fictional dashboard labels, the `X-CityPulse-Data-Kind: synthetic` response header, the `sample`-only cohort list, sample provenance and `404` responses for November cohort routes. Free instances can spin down after inactivity. Reload the dashboard after a restart to refresh pagination cursors. [Free service behavior](https://render.com/docs/free)

The app uses one worker, caps simultaneous connections or tasks at 32, and sets a five-second keep-alive timeout. Request targets are limited to 2 KiB, headers to 16 KiB, and requests with bodies are rejected.

## Roll back or take the demo offline

On the service's **Deploys** page, roll back to a retained, previously verified synthetic deploy. Confirm the target revision and rerun the HTTPS checks above. A dashboard rollback disables automatic deploys. If this is the first deploy, the prior artifact is unavailable, or synthetic isolation fails, suspend the service and confirm the public demo is offline. Resume only after the corrected, approved revision passes verification. [Render rollbacks](https://render.com/docs/rollbacks)
