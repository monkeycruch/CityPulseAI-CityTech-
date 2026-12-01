"""Fetch bounded date windows of NYC 311 service requests via SODA."""
import os
from datetime import date
import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

URL = "https://data.cityofnewyork.us/resource/erm2-nwe9.json"
TYPES = ("Pothole", "Street Condition", "Sidewalk Condition", "Street Light Condition")
FIELDS = ("unique_key", "created_date", "closed_date", "complaint_type",
          "descriptor", "borough", "latitude", "longitude", "status")

def fetch_311(start, end, page_size=1000, max_rows=10000):
    """Read [start, end); fail rather than silently truncate at max_rows."""
    start, end = date.fromisoformat(start), date.fromisoformat(end)
    if start >= end or not 1 <= page_size <= 5000 or max_rows < 1:
        raise ValueError("Invalid date window or row/page limit")
    types = ",".join("'" + x + "'" for x in TYPES)
    where = (f"created_date >= '{start}T00:00:00' AND "
             f"created_date < '{end}T00:00:00' AND complaint_type IN ({types})")
    rows = []
    with requests.Session() as session:
        session.mount("https://", HTTPAdapter(max_retries=Retry(
            total=4, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["GET"])))
        token = os.getenv("SOCRATA_TOKEN")
        if token:
            session.headers["X-App-Token"] = token
        while True:
            size = min(page_size, max_rows + 1 - len(rows))
            response = session.get(URL, params={
                "$select": ",".join(FIELDS), "$where": where,
                "$order": "created_date ASC, unique_key ASC",
                "$limit": size, "$offset": len(rows)}, timeout=60)
            response.raise_for_status()
            batch = response.json()
            if not isinstance(batch, list):
                raise RuntimeError("Unexpected 311 response")
            rows.extend(batch)
            if len(rows) > max_rows:
                raise RuntimeError("Row cap exceeded; narrow the date window or increase --max-rows")
            if len(batch) < size:
                break
    return pd.DataFrame(rows, columns=FIELDS)
