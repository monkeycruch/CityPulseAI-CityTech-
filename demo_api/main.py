"""Run from the sandbox root with .venv/Scripts/python.exe -m demo_api.main."""
import hashlib
import hmac
import json
import secrets
from contextlib import asynccontextmanager
from typing import Annotated, Literal

import uvicorn
from fastapi import FastAPI, HTTPException, Path, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .catalog import Catalog, PERIODS, ROOT, dir_reason

Cohort = Literal["week1","week2","combined"]
Kind = Literal["incidents","reviews","exclusions","map"]
Id = Annotated[str, Path(pattern=r"^[0-9]{1,32}$")]
UI = ROOT/"demo_ui"


class Filters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    limit: int = Field(default=30,ge=1,le=1000)
    cursor: str | None = Field(default=None,max_length=48)
    tier: Literal["Low","Medium","High","Critical"] | None = None
    hazard: bool | None = None


@asynccontextmanager
async def lifespan(app):
    app.state.catalog = Catalog(ROOT/"output")
    app.state.cursor_key = secrets.token_bytes(32)
    yield


app = FastAPI(title="CityPulse historical development API",lifespan=lifespan,
              docs_url=None,redoc_url=None,openapi_url=None)
app.add_middleware(TrustedHostMiddleware,allowed_hosts=["127.0.0.1","localhost"])


@app.middleware("http")
async def local_content(request, call_next):
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = ("default-src 'self'; script-src 'self'; style-src 'self'; "
        "connect-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.get("/")
def dashboard():
    return FileResponse(UI/"index.html")


@app.get("/ui/{asset}")
def asset(asset: Literal["dashboard.css","dashboard.js","map.js","mark.svg"]):
    return FileResponse(UI/asset)


@app.get("/api/v1/cohorts")
def cohorts():
    return {"cohorts":list(PERIODS),"context":"Historical November 2026 development data"}


@app.get("/api/v1/geography")
def geography(request: Request):
    return Response(request.app.state.catalog.geometry,media_type="application/geo+json")


@app.get("/api/v1/cohorts/{cohort}/metrics")
def metrics(cohort: Cohort, request: Request):
    return JSONResponse(request.app.state.catalog.metrics[PERIODS[cohort]])


@app.get("/api/v1/cohorts/{cohort}/allocation")
def allocation(cohort: Cohort, request: Request):
    rows = request.app.state.catalog.metrics[PERIODS[cohort]]["allocation"]
    return {"items":[dict(row,dir_reason=dir_reason(row)) for row in rows]}


@app.get("/api/v1/cohorts/{cohort}/provenance")
def provenance(cohort: Cohort, request: Request):
    catalog = request.app.state.catalog
    runs = catalog.provenance if cohort=="combined" else {cohort:catalog.provenance[cohort]}
    return dict(catalog.common,runs=runs)


def lookup(cohort, key, request):
    row = request.app.state.catalog.by_id.get(key)
    if row is None or cohort not in ("combined",row["cohort"]):
        raise HTTPException(404,"Incident is outside this cohort")
    return row


@app.get("/api/v1/cohorts/{cohort}/incidents/{key}")
def detail(cohort: Cohort,key: Id,request: Request):
    return JSONResponse(lookup(cohort,key,request))


@app.get("/api/v1/cohorts/{cohort}/incidents/{key}/score")
def score(cohort: Cohort,key: Id,request: Request):
    return JSONResponse(lookup(cohort,key,request))


def token(secret, context, offset):
    message = json.dumps([*context,offset],separators=(",",":")).encode()
    return f"{offset}."+hmac.new(secret,message,hashlib.sha256).hexdigest()[:24]


@app.get("/api/v1/cohorts/{cohort}/{kind}")
def listing(cohort: Cohort, kind: Kind, request: Request, filters: Annotated[Filters,Query()]):
    catalog = request.app.state.catalog
    records = catalog.rows[cohort]
    rows = [r for r in records
            if (kind!="reviews" or r["operational_review_required"])
            and (kind!="exclusions" or r["status"]=="excluded")
            and (kind!="map" or r["coordinates"] is not None)
            and (filters.tier is None or r["priority_tier"]==filters.tier)
            and (filters.hazard is None or r["hazard_review_required"]==filters.hazard)]
    context = (cohort,kind,filters.tier,filters.hazard)
    secret = request.app.state.cursor_key
    offset = 0
    if filters.cursor is not None:
        value = filters.cursor.partition(".")[0]
        if not value.isascii() or not value.isdigit() or not filters.cursor.isascii():
            raise HTTPException(422,"Invalid cursor")
        offset = int(value)
        if not hmac.compare_digest(filters.cursor,token(secret,context,offset)) or offset>=len(rows):
            raise HTTPException(422,"Invalid cursor for this selection")
    page = rows[offset:offset+filters.limit]
    end = offset+len(page)
    result = dict(total=len(rows),next_cursor=token(secret,context,end) if end<len(rows) else None)
    if kind=="map":
        result.update(type="FeatureCollection",omitted_unlocated=catalog.metrics[PERIODS[cohort]]["workload"]["excluded"],
                      features=[{"type":"Feature","id":r["unique_key"],"geometry":{"type":"Point","coordinates":r["coordinates"]},
                                 "properties":{"tier":r["priority_tier"],"fallback":r["missing_estimate_fallback"],
                                               "borough_mismatch":r["borough_mismatch"]}} for r in page])
        return JSONResponse(result,media_type="application/geo+json")
    return JSONResponse(dict(result,items=page))


if __name__=="__main__":
    uvicorn.run(app,host="127.0.0.1",port=8765)
