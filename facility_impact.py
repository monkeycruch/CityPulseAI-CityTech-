"""Offline geographic impact experiment using a frozen NYC FacDB snapshot."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from scoring_formula import score_dataframe
from fairness import fairness_report

URL = "https://data.cityofnewyork.us/resource/ji82-xba5.json"
VERSION = "facdb-nearest-v1"
HYBRID_VERSION = "facdb-hybrid-v1"
EARTH_RADIUS_M = 6371008.8
RULES = {
    "school": ("SCHOOLS (K-12)", (
        "CHARTER K-12 SCHOOLS", "NON-PUBLIC K-12 SCHOOLS",
        "PUBLIC AND PRIVATE SPECIAL EDUCATION SCHOOLS", "PUBLIC K-12 SCHOOLS"), 1.0),
    "health": ("HEALTH CARE", ("HOSPITALS AND CLINICS",), 1.0),
    "transport": ("TRANSPORTATION", ("BUS DEPOTS AND TERMINALS",
                                    "PORTS AND FERRY LANDINGS"), 0.5),
    "senior": ("HUMAN SERVICES", ("SENIOR SERVICES",), 0.5),
}
FIELDS = ["uid", "facname", "boro", "latitude", "longitude", "facgroup", "facsubgrp", "factype"]
WHERE = " OR ".join(
    "(facgroup = '" + group + "' AND facsubgrp IN (" +
    ",".join("'" + s + "'" for s in subgroups) + "))"
    for group, subgroups, _ in RULES.values())


def digest(records):
    return hashlib.sha256(json.dumps(records, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def load_snapshot(path):
    """Reuse the same source snapshot for every evaluation; never silently refresh."""
    path = Path(path)
    if path.exists():
        snapshot = json.loads(path.read_text(encoding="utf-8"))
    else:
        with requests.Session() as session:
            session.mount("https://", HTTPAdapter(max_retries=Retry(
                total=4, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504],
                allowed_methods=["GET"])))
            token = os.getenv("SOCRATA_TOKEN")
            if token:
                session.headers["X-App-Token"] = token

            def get(params):
                response = session.get(URL, params={"$where": WHERE, **params}, timeout=60)
                response.raise_for_status()
                data = response.json()
                if not isinstance(data, list):
                    raise ValueError("Unexpected FacDB response")
                return data

            count = int(get({"$select": "count(*) as total"})[0]["total"])
            if not 0 < count <= 30000:
                raise ValueError("Unexpected facility record count")
            records = []
            while len(records) < count:
                batch = get({"$select": ",".join(FIELDS), "$order": "uid ASC",
                             "$limit": min(1000, count-len(records)), "$offset": len(records)})
                if not batch:
                    raise ValueError("Incomplete facility download")
                records.extend(batch)
            if len(records) != count or int(get({"$select":"count(*) as total"})[0]["total"]) != count:
                raise ValueError("Facility count changed during download; retry")
        snapshot = {"source": URL, "where": WHERE, "retrieved_utc": datetime.now(timezone.utc).isoformat(),
                    "record_count": count, "sha256": digest(records), "records": records}
        # Validate before caching; the count check cannot guarantee a transactional snapshot.
        validate_snapshot(snapshot)
        prepare_facilities(records)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(snapshot, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
    validate_snapshot(snapshot)
    return snapshot


def validate_snapshot(snapshot):
    records = snapshot["records"]
    if (snapshot["source"] != URL or snapshot["where"] != WHERE or
            not isinstance(records, list) or not records or
            snapshot["record_count"] != len(records) or snapshot["sha256"] != digest(records)):
        raise ValueError("Invalid or mismatched facility snapshot")
    ids = [r.get("uid") for r in records]
    if any(not isinstance(i, str) or not i.strip() for i in ids) or len(set(ids)) != len(ids):
        raise ValueError("Missing or duplicate facility identifiers; inspect source")


def valid_coordinates(df):
    lat = pd.to_numeric(df["latitude"], errors="coerce")
    lon = pd.to_numeric(df["longitude"], errors="coerce")
    # Broad NYC-area bounds; not a municipal boundary test.
    valid = lat.between(40.45, 40.95) & lon.between(-74.30, -73.65)
    return lat, lon, valid.fillna(False)


def prepare_facilities(records):
    df = pd.DataFrame(records).reindex(columns=FIELDS)
    df["category"] = pd.Series(pd.NA, index=df.index, dtype="string")
    for category, (group, subgroups, _) in RULES.items():
        df.loc[df.facgroup.eq(group) & df.facsubgrp.isin(subgroups), "category"] = category
    if df.category.isna().any():
        raise ValueError("Unexpected facility category in selected snapshot")
    df["latitude"], df["longitude"], valid = valid_coordinates(df)
    audit = []
    for category in RULES:
        mask = df.category.eq(category)
        total, usable = int(mask.sum()), int((mask & valid).sum())
        if not usable:
            raise ValueError(f"No usable coordinates for {category}; refusing to assign zero")
        audit.append({"category": category, "source_records": total,
                      "usable_records": usable, "invalid_coordinates": total-usable})
    return df.loc[valid].sort_values("uid").reset_index(drop=True), pd.DataFrame(audit)


def nearest(incidents, facilities, batch_size=256):
    """Vectorized Haversine distances, bounded memory; all boroughs searched."""
    ilat = np.radians(incidents.latitude.to_numpy(dtype=float))
    ilon = np.radians(incidents.longitude.to_numpy(dtype=float))
    flat = np.radians(facilities.latitude.to_numpy(dtype=float))
    flon = np.radians(facilities.longitude.to_numpy(dtype=float))
    distances, indices = [], []
    for start in range(0, len(incidents), batch_size):
        lat = ilat[start:start+batch_size, None]
        lon = ilon[start:start+batch_size, None]
        a = np.sin((flat[None,:]-lat)/2)**2 + np.cos(lat)*np.cos(flat[None,:])*np.sin((flon[None,:]-lon)/2)**2
        idx = np.argmin(a, axis=1)
        best = a[np.arange(len(idx)), idx]
        distances.extend(2*EARTH_RADIUS_M*np.arcsin(np.sqrt(np.clip(best,0,1))))
        indices.extend(idx)
    return np.asarray(distances), np.asarray(indices, dtype=int)


def distance_factor(distance_m):
    d = np.asarray(distance_m, dtype=float)
    if not np.isfinite(d).all() or (d < 0).any():
        raise ValueError("Invalid facility distance")
    return np.select([d <= 200, d <= 400, d <= 500], [1., .5, .25], default=0.)


def hybrid_impact(geographic, baseline=0.0):
    """Uniform baseline with remaining score budget allocated to proximity."""
    baseline = float(baseline)
    geo = np.asarray(geographic, dtype=float)
    if not np.isfinite(baseline) or not 0 <= baseline <= 3:
        raise ValueError("Impact baseline must be finite and in [0, 3]")
    if not np.isfinite(geo).all() or (geo < 0).any() or (geo > 3).any():
        raise ValueError("Geographic impact must be finite and in [0, 3]")
    return baseline + (3-baseline)/3 * geo


def enrich(df, snapshot, baseline=0.0):
    baseline = float(baseline)
    hybrid_impact([], baseline)
    validate_snapshot(snapshot)
    if df.empty or df.unique_key.isna().any() or not df.unique_key.is_unique:
        raise ValueError("Expected nonempty scored input with unique identifiers")
    if "impact_version" in df.columns:
        raise ValueError("Use a pre-impact scored input")
    facilities, audit = prepare_facilities(snapshot["records"])
    out = df.copy().reset_index(drop=True)
    out["latitude"], out["longitude"], valid = valid_coordinates(out)
    if not valid.all():
        raise ValueError("Invalid incident coordinates; inspect before scoring")
    out["impact_borough"] = out["impact"]
    out["priority_score_pre_impact"] = out["priority_score"]
    out["priority_tier_pre_impact"] = out["priority_tier"]
    out["impact"] = 0.
    for category, (_, _, weight) in RULES.items():
        subset = facilities.loc[facilities.category.eq(category)].reset_index(drop=True)
        d, idx = nearest(out, subset)
        contribution = weight * distance_factor(d)
        out[f"impact_{category}_distance_m"] = d.round(3)
        out[f"impact_{category}_facility_uid"] = subset.uid.to_numpy()[idx]
        out[f"impact_{category}_facility_name"] = subset.facname.to_numpy()[idx]
        out[f"impact_{category}_contribution"] = contribution
        out["impact"] += contribution
    out["impact_geographic"] = out["impact"]
    out["impact"] = hybrid_impact(out["impact_geographic"], baseline)
    out["impact_baseline"] = baseline
    version = VERSION if baseline == 0 else HYBRID_VERSION
    out = score_dataframe(out)
    out["impact_version"] = version
    out["facility_snapshot_id"] = snapshot["sha256"]
    if "feature_version" in out:
        suffix = version if baseline == 0 else f"{version}-baseline-{baseline}"
        out["feature_version"] = out["feature_version"].astype(str) + "+" + suffix
    return out, audit


def export(df, snapshot, output, baseline=0.0):
    out, audit = enrich(df, snapshot, baseline)
    root = Path(output)
    root.mkdir(parents=True, exist_ok=True)
    out.to_csv(root / "impact_scored.csv", index=False)
    audit.to_csv(root / "facility_audit.csv", index=False)
    fairness_report(out).to_csv(root / "fairness.csv", index=False)
    pd.crosstab(out.priority_tier_pre_impact, out.priority_tier).to_csv(root / "tier_changes.csv")
    summary = {"records": len(out), "impact_version": out.impact_version.iloc[0],
               "impact_baseline": float(out.impact_baseline.iloc[0]),
               "geographic_impact_mean": float(out.impact_geographic.mean()),
               "zero_geographic_impact": int(out.impact_geographic.eq(0).sum()),
               "facility_snapshot_id": snapshot["sha256"],
               "facility_snapshot_retrieved_utc": snapshot["retrieved_utc"],
               "source_facilities": int(audit.source_records.sum()),
               "usable_facilities": int(audit.usable_records.sum()),
               "impact_mean": float(out.impact.mean()),
               "impact_min": float(out.impact.min()), "impact_max": float(out.impact.max()),
               "zero_impact": int(out.impact.eq(0).sum()),
               "changed_tiers": int(out.priority_tier.ne(out.priority_tier_pre_impact).sum()),
               "priority_counts": out.priority_tier.value_counts().reindex(
                   ["Critical","High","Medium","Low"],fill_value=0).to_dict(),
               "warning": "Present-day facility snapshot; historical presence and actual impact unverified."}
    if "hazard_review_required" in out:
        flagged = out.hazard_review_required.astype("string").str.casefold().eq("true")
        summary["flagged_below_high"] = int((flagged & ~out.priority_tier.isin(["High","Critical"])).sum())
    (root / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--snapshot", type=Path, default=Path("output/facility_cache/facdb_v1.json"))
    p.add_argument("--baseline", type=float, default=0.0,
                   help="Universal impact baseline in [0,3]; default 0 preserves pure geographic scoring")
    args = p.parse_args()
    try:
        hybrid_impact([], args.baseline)
    except ValueError as exc:
        p.error(str(exc))
    if args.output.resolve() == args.input.parent.resolve():
        p.error("Use a separate output directory")
    df = pd.read_csv(args.input, dtype={"unique_key":"string"})
    snapshot = load_snapshot(args.snapshot)
    print(json.dumps(export(df, snapshot, args.output, args.baseline), indent=2))


if __name__ == "__main__":
    main()
