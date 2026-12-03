"""Prepare NYC tract age and disability estimates and audit incident matches offline."""
import argparse
import csv
import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

from cache_census import CACHE

COUNTIES = {"005": "Bronx", "047": "Brooklyn", "061": "Manhattan",
            "081": "Queens", "085": "Staten Island"}
TABLES = {"B01001": "age65", "B18101": "disability"}
AGE_LABELS = ["65 and 66 years", "67 to 69 years", "70 to 74 years",
              "75 to 79 years", "80 to 84 years", "85 years and over"]


def selected_lines(table, shells):
    rows = shells.loc[shells["Table ID"].eq(table)].copy()
    universe = "Total population" if table == "B01001" else "Civilian noninstitutionalized population"
    selected = rows.Label.isin(AGE_LABELS if table == "B01001" else ["With a disability"])
    ids = rows.loc[selected, "Unique ID"].tolist()
    lines = [int(x.split("_")[1]) for x in ids]
    expected = ([*range(20, 26), *range(44, 50)] if table == "B01001"
                else [*range(4, 20, 3), *range(23, 39, 3)])
    total = rows.loc[rows["Unique ID"].eq(table + "_001"), "Label"].tolist()
    if lines != expected or total != ["Total:"] or set(rows.Universe) != {universe}:
        raise ValueError(f"Unexpected official table definitions for {table}")
    return lines, rows.loc[selected | rows["Unique ID"].eq(table + "_001")]


def read_tracts(table, lines):
    prefixes = tuple("1400000US36" + c for c in COUNTIES)
    with (CACHE / f"acsdt5y2024-{table.lower()}.dat").open(encoding="utf-8-sig") as src:
        header = src.readline().strip().split("|")
        records = csv.reader((line for line in src if line.startswith(prefixes)), delimiter="|")
        frame = pd.DataFrame(records, columns=header)
    frame["GEOID"] = frame.GEO_ID.str.removeprefix("1400000US").astype("string")
    if frame.empty or not frame.GEOID.str.fullmatch(r"[0-9]{11}").all() or not frame.GEOID.is_unique:
        raise ValueError(f"Missing, malformed or duplicate NYC tract identifiers in {table}")
    cols = [f"{table}_{kind}{line:03d}" for line in [1, *lines] for kind in "EM"]
    return frame.set_index("GEOID")[cols]


def derive(raw, table, lines):
    name = TABLES[table]
    values = raw.apply(pd.to_numeric, errors="coerce")
    negative = values.lt(0)
    values = values.mask(negative)
    nums = values[[f"{table}_E{i:03d}" for i in lines]].set_axis(lines, axis=1)
    margins = values[[f"{table}_M{i:03d}" for i in lines]].set_axis(lines, axis=1)
    num = nums.sum(axis=1, skipna=False)
    denom = values[f"{table}_E001"]
    if num.gt(denom).any():
        raise ValueError(f"Numerator exceeds its universe in {table}")
    prop = num.div(denom.where(denom.gt(0)))
    # Census permits using only the largest zero-count MOE in the sum.
    zero_max = margins.where(nums.eq(0), 0).max(axis=1)
    variance = margins.where(nums.ne(0), 0).pow(2).sum(axis=1) + zero_max.pow(2)
    variance = variance.where(nums.notna().all(axis=1) & margins.notna().all(axis=1))
    denominator_term = (prop * values[f"{table}_M001"]).pow(2)
    radicand = variance - denominator_term
    fallback = radicand.lt(0)
    pct_moe = 100 * np.sqrt(radicand.where(~fallback, variance + denominator_term)) / denom.where(denom.gt(0))
    out = raw.copy()
    for key, series in {"count": num, "denominator": denom, "pct": 100 * prop,
                        "count_moe_derived": np.sqrt(variance), "pct_moe_derived": pct_moe,
                        "ratio_fallback": fallback, "negative_cells": negative.sum(axis=1),
                        "unavailable_cells": values.isna().sum(axis=1)}.items():
        out[f"{name}_{key}"] = series
    return out


def match_incidents(frame, polygons, demographics):
    out = frame.reset_index(drop=True).copy()
    out["source_row"] = out.index
    out["duplicate_incident"] = out.unique_key.duplicated(keep=False)
    lat = pd.to_numeric(out.latitude, errors="coerce")
    lon = pd.to_numeric(out.longitude, errors="coerce")
    valid = lat.between(-90, 90) & lon.between(-180, 180)
    points = gpd.GeoDataFrame(out.loc[valid, ["source_row"]],
                              geometry=gpd.points_from_xy(lon[valid], lat[valid]), crs=4326)
    joined = points.to_crs(polygons.crs).sjoin(polygons[["GEOID", "geometry"]], predicate="intersects")
    candidates = joined.groupby("source_row").GEOID.agg(lambda s: "|".join(sorted(s)))
    out["candidate_geoids"] = out.source_row.map(candidates)
    out["candidate_count"] = out.source_row.map(joined.groupby("source_row").size()).fillna(0).astype(int)
    out["match_status"] = np.select([~valid, out.candidate_count.eq(0), out.candidate_count.gt(1)],
                                    ["invalid_coordinates", "unmatched", "ambiguous"], default="matched")
    out["GEOID"] = out.candidate_geoids.where(out.match_status.eq("matched")).astype("string")
    out["tract_borough"] = out.GEOID.str[2:5].map(COUNTIES)
    out["borough_mismatch"] = out.borough.astype("string").str.strip().str.title().ne(out.tract_borough).where(out.GEOID.notna())
    out = out.join(demographics, on="GEOID", validate="many_to_one")
    out["missing_demographics"] = out[["age65_pct", "disability_pct"]].isna().any(axis=1)
    if len(out) != len(frame) or not out.source_row.is_unique:
        raise ValueError("Incident row identity changed during matching")
    return out


def prepare(snapshot, dest):
    dest.mkdir(parents=True, exist_ok=True)
    shells = pd.read_csv(CACHE / "ACS20245YR_Table_Shells.txt", sep="|", encoding="utf-8-sig", encoding_errors="replace")
    polygons = gpd.read_file(CACHE / "tl_2024_36_tract.zip")
    polygons = polygons.loc[polygons.STATEFP.eq("36") & polygons.COUNTYFP.isin(COUNTIES)].copy()
    if (not polygons.GEOID.is_unique or not polygons.GEOID.str.fullmatch(r"[0-9]{11}").all()
            or polygons.geometry.is_empty.any() or not polygons.geometry.is_valid.all() or polygons.crs is None):
        raise ValueError("Invalid NYC tract geometries or keys")
    demo = polygons.set_index("GEOID").COUNTYFP.map(COUNTIES).to_frame("borough")
    definitions = []
    for table in TABLES:
        lines, labels = selected_lines(table, shells)
        definitions.append(labels)
        frame = derive(read_tracts(table, lines), table, lines)
        if not frame.index.difference(demo.index).empty:
            raise ValueError(f"ACS tracts without TIGER boundaries: {table}")
        demo = demo.join(frame, validate="one_to_one")
    pd.concat(definitions).to_csv(dest / "selected_definitions.csv", index=False)
    demo.sort_index().to_csv(dest / "tract_demographics.csv")
    stats = []
    for region, group in [("NYC", demo), *demo.groupby("borough")]:
        for name in TABLES.values():
            pct = group[name + "_pct"].dropna()
            available = group.loc[pct.index]
            moe = available[name + "_pct_moe_derived"].dropna()
            numerator = available[name + "_count"].sum()
            denominator = available[name + "_denominator"].sum()
            stats.append(dict(region=region, indicator=name, tracts=len(group), valid=len(pct),
                              zero_denominator=int(group[name + "_denominator"].eq(0).sum()),
                              numerator=numerator, denominator=denominator, weighted_pct=100*numerator/denominator,
                              **{f"p{p}": pct.quantile(p/100) for p in [0, 10, 25, 50, 75, 90, 100]},
                              moe_available=len(moe), moe_p50=moe.median(), moe_p90=moe.quantile(.9),
                              moe_exceeds_pct=int(moe.gt(pct.reindex(moe.index)).sum()),
                              ratio_fallback=int(group[name + "_ratio_fallback"].sum()),
                              negative_cells=group[name + "_negative_cells"].sum(),
                              unavailable_cells=group[name + "_unavailable_cells"].sum()))
    pd.DataFrame(stats).to_csv(dest / "distributions.csv", index=False)
    audits = {}
    keys = {}
    for week in ("week1", "week2"):
        weekly = snapshot / week
        raw = pd.read_csv(weekly / "raw.csv", dtype={"unique_key": "string"})
        base = pd.read_csv(weekly / "base/citypulse_real_311_scored.csv", dtype={"unique_key": "string"})
        impact = weekly / "impact/impact_scored.csv"
        comparison = pd.read_csv(impact, dtype={"unique_key": "string"}) if impact.is_file() else base
        if set(comparison.unique_key) != set(base.unique_key) or len(comparison) != len(base):
            raise ValueError("Impact and base incident populations differ")
        keys[week] = set(comparison.unique_key)
        for kind, frame in (("raw", raw), ("development", comparison)):
            out = match_incidents(frame, polygons, demo.drop(columns="borough"))
            out["in_development_keys"] = out.unique_key.isin(keys[week])
            out.to_csv(dest / f"{week}_{kind}.csv", index=False)
            audits[f"{week}_{kind}"] = dict(rows=len(out), matches=out.match_status.value_counts().to_dict(),
                duplicate_rows=int(out.duplicate_incident.sum()), borough_mismatch=int(out.borough_mismatch.sum()),
                missing_demographics=int(out.missing_demographics.sum()),
                matched_missing_demographics=int((out.GEOID.notna() & out.missing_demographics).sum()),
                complete_demographics=int((~out.missing_demographics).sum()),
                incident_input=("raw" if kind == "raw" else "hybrid" if impact.is_file() else "base"))
    audits["shared_development_keys"] = len(keys["week1"] & keys["week2"])
    (dest / "coverage.json").write_text(json.dumps(audits, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot_dir", type=Path)
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    prepare(args.snapshot_dir, args.output_dir)
