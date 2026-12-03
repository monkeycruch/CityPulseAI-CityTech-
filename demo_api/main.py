"""Run from the sandbox root with .venv/Scripts/python.exe -m demo_api.main."""
import argparse
import secrets
from contextlib import asynccontextmanager

import uvicorn

from .catalog import Catalog, ROOT
from .routes import create_demo_app


@asynccontextmanager
async def lifespan(app):
    if getattr(app.state, "sample", False):
        from .sample import SampleCatalog
        app.state.catalog = SampleCatalog()
    else:
        app.state.catalog = Catalog(ROOT/"output")
    app.state.cursor_key = secrets.token_bytes(32)
    yield


app = create_demo_app(
    title="CityPulse historical development API",
    lifespan=lifespan,
    allowed_hosts=["127.0.0.1", "localhost"],
    local=True,
)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", action="store_true", help="Serve only the bundled synthetic demonstration")
    app.state.sample = parser.parse_args().sample
    uvicorn.run(app,host="127.0.0.1",port=8765)
