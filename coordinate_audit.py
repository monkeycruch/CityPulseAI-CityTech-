"""Audit two frozen development extracts and export their unscored records for manual review."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from accessibility_data import digest
from clean_data import BOROUGHS, clean_311
from hazard_review import URGENT, REVIEW, VERSION as HAZARD_VERSION


def axis_status(series, limit):
    text = series.astype("string").str.strip()
    missing = text.isna() | text.eq("")
    value = pd.to_numeric(text, errors="coerce").astype(float)
    nonfinite_token = text.str.lower().isin(["nan", "+nan", "-nan", "inf", "+inf", "-inf",
                                             "infinity", "+infinity", "-infinity"])
    return np.select([missing, nonfinite_token, value.isna(), ~np.isfinite(value),
                      value.abs().gt(limit)], ["missing","nonfinite","nonnumeric","nonfinite","out_of_range"],
                     default="valid")


def audit_rows(raw, spatial, retained_ids):
    if raw.unique_key.duplicated().any() or spatial.unique_key.duplicated().any():
        raise ValueError("Duplicate source IDs require a row-level reconciliation")
    if set(raw.unique_key) != set(spatial.unique_key) or not retained_ids.issubset(set(raw.unique_key)):
        raise ValueError("Frozen raw, spatial and development extracts disagree on IDs")
    out = raw.merge(spatial[["unique_key","match_status","tract_borough","GEOID","candidate_count"]],
                    on="unique_key", validate="one_to_one")
    out["retained"] = out.unique_key.isin(retained_ids)
    out["source_borough"] = out.borough.str.strip().str.title()
    out["recognized_source_borough"] = out.source_borough.isin(BOROUGHS)
    out["latitude_status"] = axis_status(out.latitude, 90)
    out["longitude_status"] = axis_status(out.longitude, 180)
    valid = out.latitude_status.eq("valid") & out.longitude_status.eq("valid")
    lat = pd.to_numeric(out.latitude, errors="coerce").astype(float)
    lon = pd.to_numeric(out.longitude, errors="coerce").astype(float)
    in_box = lat.between(40.4774,40.9176) & lon.between(-74.2591,-73.7004)
    mismatch = out.tract_borough.notna() & out.source_borough.ne(out.tract_borough)
    out["coordinate_finding"] = np.select([
        out.latitude_status.eq("missing") & out.longitude_status.eq("missing"),
        ~valid, ~in_box, out.match_status.eq("unmatched"), out.match_status.eq("ambiguous"), mismatch],
        ["both_missing","see_axis_status","outside_cleaning_bounds","no_NYC_tract",
         "ambiguous_tract","source_tract_borough_disagreement"], default="consistent")
    out["exclusion_reason"] = np.select([out.retained, ~valid, ~in_box],
        ["retained","unusable_coordinate_pair","outside_cleaning_bounds"], default="other_cleaning_filter")
    desc = out.descriptor.astype("string").str.strip().str.casefold()
    out["hazard_review_version"] = HAZARD_VERSION
    out["emergency_review_required"] = desc.isin(URGENT)
    out["hazard_review_required"] = desc.isin(URGENT) | desc.isin(REVIEW)
    out["hazard_review_level"] = np.select([desc.isin(URGENT), desc.isin(REVIEW), desc.isna() | desc.eq("")],
                                         ["urgent_review","hazard_review","descriptor_missing"], default="no_rule_match")
    out["hazard_review_reason"] = desc.map({**URGENT, **REVIEW}).fillna("")
    return out


def export(snapshot, preparation, dest):
    frames = []
    for week in ("week1","week2"):
        folder = snapshot / week
        source = folder / "raw.csv"
        if digest(source) != json.loads((folder / "source.json").read_text())["sha256"]:
            raise ValueError(f"{week} raw checksum mismatch")
        raw = pd.read_csv(source, dtype="string", keep_default_na=False)
        spatial = pd.read_csv(preparation / f"{week}_raw.csv", dtype={"unique_key":"string", "GEOID":"string"})
        retained = set(pd.read_csv(preparation / f"{week}_development.csv", usecols=["unique_key"],
                                   dtype="string").unique_key)
        if set(clean_311(raw).unique_key) != retained:
            raise ValueError(f"{week} retained keys disagree with frozen cleaning rules")
        frames.append(audit_rows(raw, spatial, retained).assign(week=week))
    data = pd.concat(frames, ignore_index=True)
    if not data.unique_key.is_unique:
        raise ValueError("Overlapping development IDs")
    excluded = data.loc[~data.retained].copy()
    dest.mkdir(parents=True, exist_ok=False)
    excluded.to_csv(dest / "excluded_manual_review.csv", index=False)
    excluded.loc[excluded.hazard_review_required].to_csv(dest / "excluded_hazard_flags.csv", index=False)
    data.groupby(["week","retained","coordinate_finding","latitude_status","longitude_status"],
                 dropna=False).size().rename("rows").to_csv(dest / "coordinate_findings.csv")
    fields = ["source_borough","complaint_type","descriptor"]
    summary = data.assign(excluded=~data.retained, excluded_hazard=~data.retained & data.hazard_review_required)
    summary.groupby(["week", *fields], dropna=False).agg(raw=("unique_key","size"), excluded=("excluded","sum"),
                       excluded_hazards=("excluded_hazard","sum")).to_csv(dest / "exclusions_by_descriptor.csv")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", required=True, type=Path)
    parser.add_argument("--preparation", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a fresh output directory")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output.parent) as tmp:
        dest = Path(tmp) / "audit"
        export(args.snapshot, args.preparation, dest)
        dest.rename(args.output)
