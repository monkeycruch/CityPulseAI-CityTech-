"""Read-only dashboard routes shared by both launchers."""
import hashlib
import hmac
import json
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Path, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .catalog import PERIODS, ROOT, dir_reason


def active_cohort(cohort: Literal["week1","week2","combined","sample"], request: Request):
    if cohort not in request.app.state.catalog.rows:
        raise HTTPException(404, "Cohort unavailable in this demo mode")
    return cohort


Cohort = Annotated[str, Depends(active_cohort)]
Kind = Literal["incidents","reviews","exclusions","map"]
Id = Annotated[str, Path(pattern=r"^[0-9]{1,32}$")]
UI = ROOT/"demo_ui"


class Filters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    limit: int = Field(default=30,ge=1,le=1000)
    cursor: str | None = Field(default=None,max_length=48)
    tier: Literal["Low","Medium","High","Critical","Unscored"] | None = None
    hazard: bool | None = None
    q: str = Field(default="",max_length=160)
    borough: Literal["Bronx","Brooklyn","Manhattan","Queens","Staten Island"] | None = None
    trigger: Literal["high_or_critical","hazard_flag","high_or_critical_and_hazard","no_trigger"] | None = None
    emergency: bool | None = None
    min_score: float | None = Field(default=None,ge=1,le=14.5)
    max_score: float | None = Field(default=None,ge=1,le=14.5)
    sort: Literal["score_desc","score_asc","id_asc","id_desc"] = "score_desc"

    def matches(self,row,query):
        points = row["priority_score"]
        trigger = row["operational_review_reason"]
        if row["status"] == "excluded":
            trigger = "hazard_flag" if row["hazard_review_required"] else "no_trigger"
        return ((not query or query in row["unique_key"] or query in (row["descriptor"] or "").casefold())
                and (self.borough is None or self.borough.casefold() == row["borough"].casefold())
                and (self.tier is None or self.tier == (row["priority_tier"] or "Unscored"))
                and (self.hazard is None or self.hazard == row["hazard_review_required"])
                and (self.emergency is None or self.emergency == row["emergency_review_required"])
                and (self.trigger is None or self.trigger == trigger)
                and (self.min_score is None or points is not None and points >= self.min_score)
                and (self.max_score is None or points is not None and points <= self.max_score))


def create_demo_app(*, title, lifespan, allowed_hosts, local=False):
    app = FastAPI(
        title=title, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None,
        redirect_slashes=local,
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts, www_redirect=local)
    app.middleware("http")(demo_content)
    app.include_router(router)
    return app


router = APIRouter()


async def demo_content(request, call_next):
    response = await call_next(request)
    response.headers["X-CityPulse-Data-Kind"] = "synthetic" if getattr(request.app.state, "sample", False) else "november_archive"
    response.headers["Content-Security-Policy"] = ("default-src 'self'; script-src 'self'; style-src 'self'; "
        "connect-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@router.get("/")
def dashboard():
    return FileResponse(UI/"index.html")


@router.get("/ui/{asset}")
def asset(asset: Literal["dashboard.css","dashboard.js","map.js","mark.svg"]):
    return FileResponse(UI/asset)


@router.get("/api/v1/cohorts")
def cohorts(request: Request):
    if getattr(request.app.state, "sample", False):
        return {"cohorts":["sample"],"data_kind":"synthetic","context":"Synthetic demonstration data"}
    return {"cohorts":list(PERIODS),"data_kind":"november_archive","context":"Historical November 2026 development data"}


@router.get("/api/v1/geography")
def geography(request: Request):
    return Response(request.app.state.catalog.geometry,media_type="application/geo+json")


@router.get("/api/v1/cohorts/{cohort}/metrics")
def metrics(cohort: Cohort, request: Request):
    return JSONResponse(request.app.state.catalog.metrics[PERIODS.get(cohort,cohort)])


@router.get("/api/v1/cohorts/{cohort}/allocation")
def allocation(cohort: Cohort, request: Request):
    rows = request.app.state.catalog.metrics[PERIODS.get(cohort,cohort)]["allocation"]
    return {"items":[dict(row,dir_reason=dir_reason(row)) for row in rows]}


@router.get("/api/v1/cohorts/{cohort}/provenance")
def provenance(cohort: Cohort, request: Request):
    catalog = request.app.state.catalog
    if cohort == "sample":
        return catalog.common
    runs = catalog.provenance if cohort=="combined" else {cohort:catalog.provenance[cohort]}
    return dict(catalog.common,runs=runs)


def lookup(cohort, key, request):
    row = request.app.state.catalog.by_id.get(key)
    if row is None or cohort not in ("combined",row["cohort"]):
        raise HTTPException(404,"Incident is outside this cohort")
    return row


@router.get("/api/v1/cohorts/{cohort}/incidents/{key}")
def detail(cohort: Cohort,key: Id,request: Request):
    return JSONResponse(lookup(cohort,key,request))


@router.get("/api/v1/cohorts/{cohort}/incidents/{key}/score")
def score(cohort: Cohort,key: Id,request: Request):
    return JSONResponse(lookup(cohort,key,request))


def token(secret, context, offset):
    message = json.dumps([*context,offset],separators=(",",":")).encode()
    return f"{offset}."+hmac.new(secret,message,hashlib.sha256).hexdigest()[:24]


@router.get("/api/v1/cohorts/{cohort}/{kind}")
def listing(cohort: Cohort, kind: Kind, request: Request, filters: Annotated[Filters,Query()]):
    catalog = request.app.state.catalog
    records = catalog.rows[cohort]
    if filters.min_score is not None and filters.max_score is not None and filters.min_score > filters.max_score:
        raise HTTPException(422,"Minimum score exceeds maximum score")
    query = filters.q.strip().casefold()
    rows = [r for r in records
            if (kind!="reviews" or r["operational_review_required"])
            and (kind!="exclusions" or r["status"]=="excluded")
            and (kind!="map" or r["coordinates"] is not None)
            and filters.matches(r,query)]
    # Catalog order is score descending, then ID ascending, with exclusions last.
    if filters.sort == "score_asc":
        rows.sort(key=lambda r:(r["priority_score"] is None,r["priority_score"],r["unique_key"]))
    elif filters.sort in ("id_asc","id_desc"):
        rows.sort(key=lambda r:r["unique_key"],reverse=filters.sort=="id_desc")
    context = (cohort,kind,filters.model_dump(exclude={"cursor"}))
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
        result.update(type="FeatureCollection",omitted_unlocated=catalog.metrics[PERIODS.get(cohort,cohort)]["workload"]["excluded"],
                      features=[{"type":"Feature","id":r["unique_key"],"geometry":{"type":"Point","coordinates":r["coordinates"]},
                                 "properties":{"tier":r["priority_tier"],"fallback":r["missing_estimate_fallback"],
                                               "borough_mismatch":r["borough_mismatch"]}} for r in page])
        return JSONResponse(result,media_type="application/geo+json")
    return JSONResponse(dict(result,items=page))
