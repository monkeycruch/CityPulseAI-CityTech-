"""Load approved bytes once before serving. This module has no scoring or acquisition entry point."""
import csv
import hashlib
import json
from io import BytesIO, StringIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "8dd22a58765e4f1d6cacd7457553bcd03dc8924177a602017fe92d491b080f4a"
TIGER = "80010cc0b3e1ef6d8c27072ec7f679f328d0e1d82b3b96cb744e8811df8221c7"
WEEKS = {"week1": "3a1042802740ce2b1cb1882301629ca75adae4b5cc34d32eb690f621f4dd1eaf",
         "week2": "e1a327b68df314d92ba04cad43982e10446208a7550ea69a3a28c98da274fd88"}
PERIODS = {"week1": "week1", "week2": "week2", "combined": "development_combined"}
COUNTIES = {"005":"Bronx", "047":"Brooklyn", "061":"Manhattan", "081":"Queens", "085":"Staten Island"}
FEATURES = ("severity", "weather", "impact", "complaints", "accessibility")


def verified(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Archived fingerprint mismatch for {path.name}")
    return data


def optional_bool(value):
    if value in ("", None):
        return None
    return {"True": True, "False": False}[value]


def number(row, field):
    value = row.get(field)
    return float(value) if value else None


def incident(row, week, scored):
    item = {name: row.get(name) or None for name in (
        "unique_key","created_date","complaint_type","descriptor","borough","hazard_review_reason","hazard_review_level",
        "latitude_status","longitude_status",
        "exclusion_reason","coordinate_finding","match_status","tract_borough","GEOID","priority_tier",
        "priority_tier_original","operational_review_reason","calibration_id","facility_snapshot_id",
        "scoring_version","accessibility_version","weather_version","feature_version")}
    for key in ("hazard_review_required","emergency_review_required","operational_review_required",
                "missing_estimate_fallback","borough_mismatch","age65_moe_exceeds_estimate","disability_moe_exceeds_estimate"):
        item[key] = optional_bool(row.get(key))
    for key in (*FEATURES,"priority_score","priority_score_original","accessibility_original","age65_pct",
                "age65_pct_moe_derived","disability_pct","disability_pct_moe_derived"):
        item[key] = number(row, key) if scored else None
    # Only the exclusion ledger carries the original coordinate audit tokens.
    item.update(latitude_token=None if scored else row.get("latitude"),
                longitude_token=None if scored else row.get("longitude"),
                cohort=week, status="scored" if scored else "excluded",
                coordinates=[number(row,"longitude"),number(row,"latitude")] if scored else None)
    return item


def dir_reason(row):
    if row["dir"] is not None:
        return None
    if not row["manhattan_scored"]:
        return "no_manhattan_scored_incidents"
    if not row["manhattan_urgent"]:
        return "zero_manhattan_urgent_rate"
    if not row["scored"]:
        return "no_borough_scored_incidents"
    raise ValueError("Unexplained unavailable DIR")


def basemap(data):
    import geopandas as gpd

    tracts = gpd.read_file(BytesIO(data), columns=["COUNTYFP","ALAND"])
    tracts = tracts.loc[tracts.COUNTYFP.isin(COUNTIES) & tracts.ALAND.gt(0)].to_crs(4326)
    tracts["geometry"] = tracts.geometry.simplify(0.00018,preserve_topology=True)
    return tracts[["COUNTYFP","geometry"]].to_json(drop_id=True).encode()


class Catalog:
    def __init__(self, output):
        evaluation = output/"phase1_review/november"
        manifest = json.loads(verified(evaluation/"manifest.json",MANIFEST))
        for filename, pin in manifest["files"].items():
            data = verified(evaluation/filename,pin)
            if filename == "metrics.json":
                self.metrics = json.loads(data)["cohorts"]
        self.rows = {}
        self.by_id = {}
        self.provenance = {}
        for week, pin in WEEKS.items():
            folder = output/"validated_development_v1"/week
            summary = json.loads(verified(folder/"summary.json",pin))
            if dict(summary,summary_sha256=pin) != manifest["inputs"][week]:
                raise ValueError("Evaluation and validated run differ")
            records, queues = [], {}
            for ledger in ("scored","excluded","scored_queue","excluded_hazards"):
                filename = ledger+".csv"
                content = verified(folder/filename,summary["output_sha256"][filename])
                reader = csv.DictReader(StringIO(content.decode("utf-8-sig"),newline=""))
                if ledger in ("scored","excluded"):
                    records.extend(incident(r,week,ledger=="scored") for r in reader)
                else:
                    queues[ledger] = [r["unique_key"] for r in reader]
            for ledger, flag, status in (("scored_queue","operational_review_required","scored"),
                                         ("excluded_hazards","hazard_review_required","excluded")):
                ids = [r["unique_key"] for r in records if r["status"]==status and r[flag]]
                if sorted(ids) != sorted(queues[ledger]):
                    raise ValueError("Archived review membership differs")
            for r in records:
                if r["unique_key"] in self.by_id:
                    raise ValueError("Duplicate incident in approved catalog")
                self.by_id[r["unique_key"]] = r
            self.rows[week] = records
            self.provenance[week] = manifest["inputs"][week]
        self.rows["combined"] = self.rows["week1"] + self.rows["week2"]
        for records in self.rows.values():
            records.sort(key=lambda r: (-(r["priority_score"] or 0),r["unique_key"]))
        self.common = dict(evaluation_sha256=MANIFEST, boundary_sha256=TIGER, candidate=manifest["candidate"],
                           checkpoint=manifest["checkpoint"], references=manifest["references"],
                           artifacts=manifest["files"], evaluator_sha256=manifest["evaluator_sha256"])
        self.geometry = basemap(verified(output/"census_cache/tl_2024_36_tract.zip",TIGER))
