"""Serve the verified fictional catalog as a public ASGI application."""

import os
import re
import secrets
from contextlib import asynccontextmanager

import uvicorn
from fastapi.responses import PlainTextResponse

from .routes import create_demo_app
from .sample import SampleCatalog


HOSTNAME = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*")
MAX_TARGET_BYTES = 2048
MAX_HEADER_BYTES = 16384


@asynccontextmanager
async def lifespan(app):
    app.state.catalog = SampleCatalog()
    app.state.sample = True
    app.state.cursor_key = secrets.token_bytes(32)
    yield


def create_app():
    hostname = (os.environ.get("CITYPULSE_PUBLIC_HOST") or os.environ.get("RENDER_EXTERNAL_HOSTNAME", "")).lower()
    if len(hostname) > 253 or not HOSTNAME.fullmatch(hostname):
        raise ValueError("Set CITYPULSE_PUBLIC_HOST or RENDER_EXTERNAL_HOSTNAME to a single hostname")

    app = create_demo_app(
        title="CityPulse synthetic demonstration API", lifespan=lifespan, allowed_hosts=[hostname],
    )

    @app.middleware("http")
    async def bound_request(request, call_next):
        scope = request.scope
        raw_path = scope.get("raw_path") or scope["path"].encode("utf-8")
        query = scope["query_string"]
        if len(raw_path) + len(query) + bool(query) > MAX_TARGET_BYTES:
            return PlainTextResponse("Request target too long", 414, headers={"Connection": "close"})
        if sum(len(name) + len(value) + 4 for name, value in scope["headers"]) > MAX_HEADER_BYTES:
            return PlainTextResponse("Request headers too large", 431, headers={"Connection": "close"})
        if "transfer-encoding" in request.headers or request.headers.get("content-length", "0") != "0":
            return PlainTextResponse("Request bodies are disabled", 413, headers={"Connection": "close"})
        return await call_next(request)

    @app.get("/healthz")
    async def health():
        return {"status": "ok"}

    return app


def main():
    port = os.environ.get("PORT", "10000")
    if not re.fullmatch(r"[0-9]{1,5}", port) or not 1 <= int(port) <= 65535:
        raise ValueError("PORT must be an integer from 1 to 65535")
    uvicorn.run(
        create_app(), host="0.0.0.0", port=int(port), workers=1, lifespan="on",
        http="h11", ws="none", proxy_headers=False, server_header=False,
        limit_concurrency=32, backlog=64, timeout_keep_alive=5, timeout_graceful_shutdown=10,
        h11_max_incomplete_event_size=MAX_HEADER_BYTES,
    )


if __name__ == "__main__":
    main()
