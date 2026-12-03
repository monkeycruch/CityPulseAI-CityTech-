"""Standalone fictional catalog. All data and provenance come from the sample bundle."""
import json
from pathlib import Path

from .catalog import incident, verified


SAMPLE_SHA256 = "b9460928917b701f751aa1d0bf5360b4aa43dd81c47461b2b9285ecf0236186f"


class SampleCatalog:
    def __init__(self):
        data = json.loads(verified(Path(__file__).with_name("sample.json"), SAMPLE_SHA256))
        records = [incident(row, "sample", row["priority_tier"] is not None) for row in data["records"]]
        self.rows = {"sample": sorted(records, key=lambda r: (-(r["priority_score"] or 0), r["unique_key"]))}
        self.by_id = {r["unique_key"]: r for r in records}
        self.metrics = {"sample": data["metrics"]}
        self.geometry = json.dumps(data["geometry"]).encode()
        self.common = {"data_kind": "synthetic", "description": data["description"], "sample_sha256": SAMPLE_SHA256}
