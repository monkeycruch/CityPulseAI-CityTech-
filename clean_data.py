"""Normalize source fields without inventing repair outcomes."""
import pandas as pd
from ingest_311 import TYPES, FIELDS

BOROUGHS = ("Bronx", "Brooklyn", "Manhattan", "Queens", "Staten Island")

def clean_311(raw):
    missing = set(("unique_key", "created_date", "complaint_type", "borough",
                   "latitude", "longitude")) - set(raw.columns)
    if missing:
        raise ValueError(f"Missing source columns: {sorted(missing)}")
    # A scored CSV uses source_status; preserve it when reprocessing.
    if "status" not in raw.columns and "source_status" in raw.columns:
        raw = raw.rename(columns={"source_status": "status"})
    df = raw.reindex(columns=FIELDS).copy()
    df["unique_key"] = df["unique_key"].astype("string").str.strip()
    df["borough"] = df["borough"].astype("string").str.strip().str.title()
    df["complaint_type"] = df["complaint_type"].astype("string").str.strip()
    for col in ["latitude", "longitude"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    for col in ["created_date", "closed_date"]:
        df[col] = pd.to_datetime(df[col], format="mixed", errors="coerce")
    valid = (df["unique_key"].str.fullmatch(r"[0-9]+").fillna(False)
             & df["created_date"].notna() & df["borough"].isin(BOROUGHS)
             & df["complaint_type"].isin(TYPES)
             & df["latitude"].between(40.4774, 40.9176)
             & df["longitude"].between(-74.2591, -73.7004))
    df = df.loc[valid].drop_duplicates("unique_key", keep="last").copy()
    df["source"] = "311"
    df = df.rename(columns={"status": "source_status"})
    elapsed = (df["closed_date"] - df["created_date"]).dt.total_seconds() / 86400
    df["days_to_311_closure"] = elapsed.where(elapsed >= 0)
    return df.sort_values(["created_date", "unique_key"]).reset_index(drop=True)
