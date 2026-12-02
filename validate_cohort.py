"""Offline single-cohort orchestration. All scoring uses the reviewed CityPulse modules."""
import argparse
import hashlib
import json
from datetime import date, datetime
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import geopandas as gpd
import pandas as pd

import accessibility_data as access
import facility_impact
import hazard_review
import operational_review
import weather_data as weather
from clean_data import clean_311
from cohort_validation import (COMMIT, NY, ROOT, check_flags, check_stage, check_window, checkpoint,
                               incident_ids, reconcile)
from coordinate_audit import audit_rows
from feature_engineering import engineer_features
from ingest_311 import FIELDS, URL as SOURCE_URL
from prepare_tracts import COUNTIES, match_incidents


def asset_hash(path, root, hashes):
    name = path.resolve().relative_to(root.resolve()).as_posix()
    if name not in hashes:
        raise ValueError(f"Missing cohort asset fingerprint: {name}")
    return hashes[name]


def verified_bytes(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"SHA-256 mismatch: {path.name}")
    return data


def cached_weather(point, start, end, root, hashes, ready_files=None):
    # Same request key as weather_data.fetch_hourly, with no network fallback.
    params = {"latitude":point[0], "longitude":point[1], "start_date":str(start), "end_date":str(end),
              "hourly":",".join(weather.VARIABLES), "timezone":"GMT", "models":weather.MODEL,
              "temperature_unit":"celsius", "precipitation_unit":"mm"}
    key = hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()
    if ready_files is not None and key + ".json" not in ready_files:
        raise ValueError("Required hourly weather was not in the readiness inventory")
    path = root / "weather_cache" / (key + ".json")
    digest = asset_hash(path, root, hashes)
    return weather.hourly_frame(json.loads(verified_bytes(path, digest))), {"sha256":digest, "request":params}


def check_dates(raw, start, end):
    dates = pd.to_datetime(raw.created_date, format="mixed", errors="raise")
    if dates.dt.tz is not None or not (dates.ge(pd.Timestamp(start)) & dates.lt(pd.Timestamp(end))).all():
        raise ValueError("Incident creation timestamps must be NYC wall times inside the declared half-open window")


def dated_csv(path, digest, start, end, *, archived=False):
    # Check only creation dates first, then parse the very same verified bytes.
    with BytesIO(verified_bytes(path, digest)) as stream:
        check_dates(pd.read_csv(stream, usecols=["created_date"], dtype="string"), start, end)
        stream.seek(0)
        if archived:
            return access.read_csv(stream)
        return pd.read_csv(stream, dtype="string", keep_default_na=False)


def check_readiness(meta, end, now, root, hashes):
    # Fingerprinted snapshot metadata must be available before inspecting validation rows.
    ready = meta.get("readiness")
    if not isinstance(ready, dict):
        raise ValueError("Missing source readiness record")
    observed_times = []
    for stamp in (meta["retrieved_utc"], ready["available_utc"]):
        observed = datetime.fromisoformat(stamp)
        if observed.tzinfo is None or observed.astimezone(NY).date() < end or observed > now:
            raise ValueError("Validation requires a closed-window source readiness record")
        observed_times.append(observed)
    if observed_times[1] < observed_times[0]:
        raise ValueError("Source readiness predates raw retrieval")
    caches = ready.get("era5_files")
    if not isinstance(caches, list) or len(set(caches)) != len(caches):
        raise ValueError("Expected an inventory of available ERA5 files")
    if not caches and ready.get("eligible_records") != 0:
        raise ValueError("Empty ERA5 inventory requires a declared all-excluded cohort")
    for name in caches:
        if Path(name).name != name or not name.endswith(".json"):
            raise ValueError("Invalid ERA5 cache inventory")
        path = root / "weather_cache" / name
        verified_bytes(path, asset_hash(path, root, hashes))
    return set(caches)


def load_cohort(source, assets, expected_hash, start, end, purpose, now):
    check_window(start, end, purpose, now)
    root = assets.parent
    hashes = json.loads(verified_bytes(assets, expected_hash))["files"]
    meta = json.loads(verified_bytes(source, asset_hash(source, root, hashes)))
    if meta["source"] != SOURCE_URL or (meta["start"], meta["end_exclusive"]) != (start.isoformat(), end.isoformat()):
        raise ValueError("Source manifest and requested window disagree")
    ready_files = check_readiness(meta, end, now, root, hashes) if purpose == "validation" else None
    path = source.with_name("raw.csv")
    if meta["sha256"] != asset_hash(path, root, hashes):
        raise ValueError("Raw source and asset fingerprints disagree")
    raw = dated_csv(path, meta["sha256"], start, end)
    if set(raw.columns) - set(FIELDS):
        raise ValueError("Expected a raw 311 source extract; unexpected input columns")
    keys = incident_ids(raw)
    if len(keys) != meta["records"]:
        raise ValueError("Raw manifest record count mismatch")
    if purpose == "validation":
        for period in ("october","week1","week2"):
            known = pd.read_csv(ROOT / "output/recovery_v1" / period / "raw.csv",
                                usecols=["unique_key"], dtype="string")
            if keys.intersection(known.unique_key):
                raise ValueError("Validation IDs overlap the frozen recovery cohorts")
    return raw, hashes, ready_files


def enrich_hybrid(clean, freeze, facility, assets_root, hashes, ready_files):
    cal = freeze["complaint_calibration"]
    base = engineer_features(clean, cal["settings"]["complaint_scores"], severity_profile="v3")
    base["calibration_id"] = cal["id"]
    base["complaint_normalization"] = "citywide"
    def fetch(point, start, end, _):
        return cached_weather(point, start, end, assets_root, hashes, ready_files)
    measured, requests = weather.enrich(base, None, fetcher=fetch)
    hybrid, _ = facility_impact.enrich(hazard_review.screen(measured), facility, baseline=1.5)
    check_stage(hybrid, freeze)
    return hybrid, requests


def verify_archived_hybrid(archived, hybrid, freeze):
    check_stage(archived, freeze)
    if incident_ids(archived) != incident_ids(hybrid):
        raise ValueError("Archived hybrid IDs disagree with the reconstructed cohort")
    for frame in (archived, hybrid):
        if "created_date" not in frame:
            raise ValueError("Archived comparison requires creation timestamps")
    pd.testing.assert_series_equal(
        pd.to_datetime(hybrid.set_index("unique_key").created_date).sort_index(),
        pd.to_datetime(archived.set_index("unique_key").created_date).sort_index(), check_dtype=False)
    cols = ["borough","descriptor","latitude","longitude","severity","weather","impact","complaints",
            "accessibility","priority_score","priority_tier","emergency_review_required","hazard_review_required"]
    pd.testing.assert_frame_equal(hybrid.set_index("unique_key")[cols].sort_index(),
                                  archived.set_index("unique_key")[cols].sort_index(),
                                  check_dtype=False, rtol=1e-13, atol=1e-13)


def run(start, end, purpose, source, assets, expected_hash, output):
    now = datetime.now(NY)
    check_window(start, end, purpose, now)  # Before opening any cohort files.
    source, assets, output = (p.resolve() for p in (source, assets, output))
    for path in (source, assets, output):
        path.relative_to(ROOT / "output")
    if output.exists():
        raise ValueError("Use a fresh output directory")
    freeze, facility, demo = checkpoint()
    raw, hashes, ready_files = load_cohort(source, assets, expected_hash, start, end, purpose, now)
    archived_path = source.parent / "impact/impact_scored.csv"
    archived = None
    if archived_path.exists() or archived_path.relative_to(assets.parent).as_posix() in hashes:
        digest = asset_hash(archived_path, assets.parent, hashes)
        archived = dated_csv(archived_path, digest, start, end, archived=True)
    # The holdout needs complete, hashed ERA5 samples as well as the closed raw snapshot.
    tiger = ROOT / "output/census_cache/tl_2024_36_tract.zip"
    polygons = gpd.read_file(tiger)
    polygons = polygons.loc[polygons.STATEFP.eq("36") & polygons.COUNTYFP.isin(COUNTIES)]
    locations = raw[["unique_key", "borough"]].assign(
        latitude=pd.to_numeric(raw.latitude, errors="coerce").astype(float),
        longitude=pd.to_numeric(raw.longitude, errors="coerce").astype(float))
    spatial = match_incidents(locations, polygons, demo.drop(columns="borough"))
    clean = clean_311(raw)
    ledger = audit_rows(raw, spatial, incident_ids(clean))
    check_flags(ledger)
    excluded = ledger.loc[~ledger.retained].copy()
    weather_inputs = {}
    if clean.empty:
        if archived is not None and not archived.empty:
            raise ValueError("Archived scores present for an all-excluded cohort")
        reviewed = pd.DataFrame(columns=["unique_key","priority_score","priority_tier","hazard_review_required",
                                        "emergency_review_required","operational_review_reason","operational_review_required"])
    else:
        hybrid, weather_inputs = enrich_hybrid(clean, freeze, facility, assets.parent, hashes, ready_files)
        if archived is not None:
            verify_archived_hybrid(archived, hybrid, freeze)
        matched = match_incidents(hybrid, polygons, demo.drop(columns="borough"))
        scored = access.enrich(matched, freeze["accessibility"]["refs"]).reset_index(drop=True)
        check_stage(scored, freeze, accessibility=True)
        reviewed = operational_review.classify(scored)
        check_stage(reviewed, freeze, accessibility=True, operational=True)
    reconcile(raw, reviewed, excluded)
    scored_review = reviewed.loc[reviewed.operational_review_required.eq(True)]
    excluded_hazards = excluded.loc[excluded.hazard_review_required]
    if incident_ids(scored_review) != incident_ids(reviewed.loc[
            reviewed.priority_tier.isin(["High", "Critical"]) | reviewed.hazard_review_required.eq(True)]):
        raise ValueError("Operational queue IDs disagree with the frozen review rule")
    # Reconcile both independent descriptor paths against the raw-record audit.
    for flag in ("hazard_review_required","emergency_review_required"):
        flagged = incident_ids(reviewed.loc[reviewed[flag].eq(True)]) | incident_ids(excluded.loc[excluded[flag]])
        if flagged != incident_ids(ledger.loc[ledger[flag]]):
            raise ValueError(f"Raw and final {flag} IDs disagree")
    summary = dict(checkpoint=COMMIT, start=start.isoformat(), end_exclusive=end.isoformat(), purpose=purpose,
                   source_manifest_sha256=asset_hash(source, assets.parent, hashes), asset_manifest_sha256=expected_hash,
                   weather_inputs=weather_inputs, raw=len(raw), scored=len(reviewed), excluded=len(excluded),
                   scored_reviews=len(scored_review), excluded_hazards=len(excluded_hazards),
                   triggered_reviews=len(scored_review)+len(excluded_hazards),
                   hazard_flags=int(ledger.hazard_review_required.sum()),
                   emergency_flags=int(ledger.emergency_review_required.sum()))
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        run_dir = Path(tmp) / "results"
        run_dir.mkdir()
        for name, frame in [("scored",reviewed), ("scored_queue",scored_review),
                            ("excluded",excluded), ("excluded_hazards",excluded_hazards)]:
            frame.to_csv(run_dir / (name+".csv"), index=False)
        summary["output_sha256"] = {p.name:access.digest(p) for p in sorted(run_dir.glob("*.csv"))}
        (run_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        run_dir.rename(output)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", required=True, type=date.fromisoformat)
    parser.add_argument("--end", required=True, type=date.fromisoformat, help="Exclusive local end date")
    parser.add_argument("--purpose", choices=["development","validation"], required=True)
    parser.add_argument("--source", required=True, type=Path, help="Cohort source.json beside raw.csv")
    parser.add_argument("--assets", required=True, type=Path, help="Snapshot manifest with relative file hashes")
    parser.add_argument("--assets-sha256", required=True, help="Previously recorded asset manifest fingerprint")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result = run(args.start, args.end, args.purpose, args.source, args.assets, args.assets_sha256, args.output)
    print(f"Verified {result['raw']} raw IDs; {result['scored']} scored, {result['excluded']} excluded.")
