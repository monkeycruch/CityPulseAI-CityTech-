"""Explicit opt-in upsert to an isolated staging table, never incidents."""
import argparse
import os
import pandas as pd
import requests

TABLE = "citypulse_311_staging"
COLS = ["unique_key","created_date","closed_date","complaint_type","descriptor",
        "borough","latitude","longitude","source_status","source","days_to_311_closure",
        "severity","weather","impact","complaints","accessibility","priority_score",
        "priority_tier","scoring_version","feature_version","calibration_id"]

def sync(csv_path, apply=False):
    df = pd.read_csv(csv_path, dtype={"unique_key": "string"})
    df = df[COLS]
    if df.empty or df.unique_key.isna().any() or df.unique_key.duplicated().any():
        raise ValueError("CSV must contain nonempty unique source keys")
    if not apply:
        print(f"Dry run: {len(df)} rows would be upserted to {TABLE}")
        return
    url = os.environ["CITYPULSE_STAGING_SUPABASE_URL"].rstrip("/")
    key = os.environ["CITYPULSE_STAGING_SUPABASE_KEY"]
    if not url.startswith("https://") or not key:
        raise ValueError("Valid staging credentials required")
    # Convert NaN to JSON null and timestamps to ISO strings from CSV.
    import json
    rows = json.loads(df.to_json(orient="records"))
    headers = {"apikey": key, "Authorization": "Bearer " + key,
               "Content-Type": "application/json",
               "Prefer": "resolution=merge-duplicates,return=minimal"}
    for i in range(0, len(rows), 500):
        response = requests.post(f"{url}/rest/v1/{TABLE}",
                                 params={"on_conflict":"unique_key"},
                                 headers=headers, json=rows[i:i+500], timeout=60)
        response.raise_for_status()
        print(f"Upserted {min(i+500,len(rows))}/{len(rows)}")
    # A failed later batch is safe to retry by key, but not atomic across batches.

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    sync(args.csv, args.apply)
