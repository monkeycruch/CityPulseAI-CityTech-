"""Experimental historical weather enrichment; never writes to a database."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
import pandas as pd
import requests
from scoring_formula import score_dataframe
from fairness import fairness_report

URL = "https://archive-api.open-meteo.com/v1/archive"
MODEL = "era5"
VERSION = "era5-prior24h-heuristic-v1"
# Representative borough points, NOT individual incident coordinates or stations.
POINTS = {"Bronx": (40.8448, -73.8648), "Brooklyn": (40.6501, -73.9496),
          "Manhattan": (40.7831, -73.9712), "Queens": (40.7282, -73.7949),
          "Staten Island": (40.5790, -74.1502)}
VARIABLES = ["temperature_2m", "precipitation", "snowfall"]

def hourly_frame(payload):
    if payload.get("utc_offset_seconds") != 0:
        raise ValueError("Expected UTC weather timestamps")
    units = payload["hourly_units"]
    if any(units.get(k) != v for k,v in {"temperature_2m":"°C",
                                        "precipitation":"mm","snowfall":"cm"}.items()):
        raise ValueError("Unexpected weather units")
    h = pd.DataFrame(payload["hourly"])
    h.index = pd.to_datetime(h.pop("time"), utc=True)
    h = h[VARIABLES].apply(pd.to_numeric, errors="raise").sort_index()
    if h.empty or not h.index.is_unique or not h.index.equals(
            pd.date_range(h.index.min(), h.index.max(), freq="h")):
        raise ValueError("Weather timestamps must be contiguous and unique")
    if not np.isfinite(h.to_numpy()).all() or (h[["precipitation","snowfall"]] < 0).any().any():
        raise ValueError("Missing or invalid weather measurements")
    return h

def fetch_hourly(point, start, end, cache):
    params = {"latitude":point[0], "longitude":point[1], "start_date":str(start),
              "end_date":str(end), "hourly":",".join(VARIABLES),
              "timezone":"GMT", "models":MODEL, "temperature_unit":"celsius",
              "precipitation_unit":"mm"}
    key = hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()
    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)
    path = cache / (key + ".json")
    if path.exists():
        payload = json.loads(path.read_text(encoding="utf-8"))
    else:
        response = requests.get(URL, params=params, timeout=60)
        response.raise_for_status()
        payload = response.json()
        hourly_frame(payload)
        path.write_text(json.dumps(payload), encoding="utf-8")
    h = hourly_frame(payload)
    return h, {"requested":list(point), "returned":[payload["latitude"],payload["longitude"]],
               "cache_file":path.name, "request":params}

def incident_hour(timestamps):
    # NYC source times are local wall-clock times. On the fall DST repeat use
    # the earlier (DST) interpretation conservatively; impossible times stay missing.
    t = pd.to_datetime(timestamps, format="mixed", errors="raise")
    if t.dt.tz is not None:
        raise ValueError("Expected timezone-naive NYC 311 timestamps")
    return t.dt.tz_localize("America/New_York", ambiguous=True, nonexistent="NaT").dt.tz_convert("UTC").dt.floor("h")

def rolling_weather(hourly):
    # At hour H, all precipitation totals end at or before H.
    r = hourly.rolling(24, min_periods=24)
    return pd.DataFrame({"weather_temp_min_c":r.temperature_2m.min(),
                         "weather_temp_max_c":r.temperature_2m.max(),
                         "weather_precip_mm":r.precipitation.sum(),
                         "weather_snow_cm":r.snowfall.sum()})

def risk_multiplier(row):
    lo, hi, rain, snow = (row[k] for k in ["weather_temp_min_c","weather_temp_max_c",
                                             "weather_precip_mm","weather_snow_cm"])
    if not np.isfinite([lo,hi,rain,snow]).all():
        raise ValueError("Incomplete prior weather window")
    # Unvalidated engineering heuristic; not an official DOT hazard standard.
    crossing = lo <= 0 < hi
    if crossing and snow > 0:
        return 1.5
    if crossing:
        return 1.4
    if snow > 0 or lo <= 0:
        return 1.3
    if rain >= 10:
        return 1.2
    if rain > 0:
        return 1.1
    return 1.0

def enrich(df, cache, fetcher=fetch_hourly):
    df = df.copy().reset_index(drop=True)
    if df.empty or not df.unique_key.is_unique or not df.borough.isin(POINTS).all():
        raise ValueError("Expected nonempty, unique scored 311 rows with valid boroughs")
    df["weather_hour_utc"] = incident_hour(df.created_date)
    if df.weather_hour_utc.isna().any():
        raise ValueError("Missing or nonexistent local incident time; inspect before scoring")
    df["weather_seasonal"] = df.weather
    df["priority_score_seasonal"] = df.priority_score
    df["priority_tier_seasonal"] = df.priority_tier
    pieces, metadata = [], {}
    for borough, sub in df.groupby("borough", sort=False):
        hours = sub.weather_hour_utc
        start = (hours.min() - pd.Timedelta(hours=24)).date()
        end = hours.max().date()
        h, metadata[borough] = fetcher(POINTS[borough], start, end, cache)
        matched = rolling_weather(h).reindex(pd.DatetimeIndex(hours))
        matched.index = sub.index
        if matched.isna().any().any():
            raise ValueError(f"Incomplete historical weather coverage: {borough}")
        part = pd.concat([sub, matched], axis=1)
        part["weather"] = part.apply(risk_multiplier, axis=1)
        pieces.append(part)
    out = score_dataframe(pd.concat(pieces).sort_index())
    out["weather_source"] = "Open-Meteo ERA5 reanalysis"
    out["weather_version"] = VERSION
    if "feature_version" in out:
        out["feature_version"] = out["feature_version"].astype(str) + "+" + VERSION
    return out, metadata

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--cache", default=Path("output/weather_cache"), type=Path)
    args = parser.parse_args()
    if args.output.resolve() == args.input.parent.resolve():
        parser.error("Use a separate output directory")
    df = pd.read_csv(args.input, dtype={"unique_key":"string"})
    out, metadata = enrich(df, args.cache)
    args.output.mkdir(parents=True, exist_ok=True)
    out.to_csv(args.output / "weather_scored.csv", index=False)
    fairness_report(out).to_csv(args.output / "fairness.csv", index=False)
    pd.crosstab(out.priority_tier_seasonal, out.priority_tier).to_csv(args.output / "tier_changes.csv")
    summary = {"records":len(out), "weather_version":VERSION, "model":MODEL,
               "weather_counts":out.weather.value_counts().sort_index().to_dict(),
               "priority_counts":out.priority_tier.value_counts().to_dict(),
               "changed_tiers":int(out.priority_tier.ne(out.priority_tier_seasonal).sum()),
               "locations":metadata}
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps({k:v for k,v in summary.items() if k != "locations"}, indent=2))

if __name__ == "__main__":
    main()
