"""Read-only checks for the CityPulse candidate at the reviewed Git checkpoint."""
import hashlib
import json
import subprocess
import zipfile
from datetime import date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

import accessibility_data as access
import facility_impact
from operational_review import boolean_flag
from scoring_formula import SCORE_MIN, SCORE_MAX, score_dataframe

ROOT = Path(__file__).resolve().parent
COMMIT = "12bccf0e644d0809f743c06721c9aa4e9d371ea7"
NY = ZoneInfo("America/New_York")
RESERVED = (date(2026, 12, 6), date(2026, 12, 13))


def check_window(start, end, purpose, now):
    if start >= end or purpose not in {"development", "validation"}:
        raise ValueError("Invalid cohort window or purpose")
    overlap = start < RESERVED[1] and RESERVED[0] < end
    if overlap or purpose == "validation":
        if (start, end) != RESERVED or purpose != "validation":
            raise ValueError("Only the exact approved window may be used for validation; it is sealed from development")
        if now.tzinfo is None or now < datetime.combine(end, time.min, NY):
            raise ValueError("Reserved cohort is sealed until its NYC end time and source readiness")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def verify_hash(path, expected, eol=None):
    if eol is None:
        actual = access.digest(path)
    else:
        data = path.read_bytes().replace(b"\r\n", b"\n")
        if eol == "CRLF":
            data = data.replace(b"\n", b"\r\n")
        actual = hashlib.sha256(data).hexdigest()
    if actual != expected:
        raise ValueError(f"SHA-256 mismatch: {path.name}")


def checkpoint():
    # The committed blob anchors the chain independently of editable local JSON.
    blob = subprocess.check_output(["git", "-C", str(ROOT), "show",
                                    COMMIT + ":docs/development-checkpoint.json"])
    ck = json.loads(blob)
    if read_json(ROOT / "docs/development-checkpoint.json") != ck:
        raise ValueError("Working checkpoint differs from the approved Git blob")
    reservation = ck["approved_validation_cohort"]
    if ([d.isoformat()+"T00:00:00" for d in RESERVED] !=
            [reservation["start_local"], reservation["end_exclusive_local"]]
            or reservation["timezone"] != NY.key):
        raise ValueError("Reservation mismatch")
    eols = ck["frozen_worktree_text_eol"]
    for name, value in ck["manifest_sha256"].items():
        verify_hash(ROOT / name, value, eols.get(name))
    for name, key in [("docs/november-holdout-protocol.md", "protocol_sha256"),
                      ("docs/development-validation-checkpoint.md", "decision_and_proposal_sha256")]:
        verify_hash(ROOT / name, ck["validation_decision"][key], eols[name])
    freeze = read_json(ROOT / "docs/operational-candidate-v1.json")
    for name, value in freeze["file_sha256"].items():
        verify_hash(ROOT / name, value, eols.get(name))
    for name, value in ck["replayed_output_sha256"].items():
        verify_hash(ROOT / name, value)
    recovery = ROOT / "output/recovery_v1"
    for name, value in read_json(recovery / "manifest.json")["files"].items():
        verify_hash(recovery / name, value)
    cache = ROOT / "output/census_cache"
    if read_json(cache / "manifest.json") != freeze["census_cache"]:
        raise ValueError("Census manifest mismatch")
    for name, item in freeze["census_cache"].items():
        verify_hash(cache / name, item["sha256"])
    tiger = cache / "tl_2024_36_tract.zip"
    verify_hash(tiger, freeze["geography"]["boundary_sha256"])
    with zipfile.ZipFile(tiger) as archive:
        for name, expected in freeze["geography"]["boundary_member_sha256"].items():
            if hashlib.sha256(archive.read(name)).hexdigest() != expected:
                raise ValueError(f"Invalid TIGER member: {name}")
    calibration = read_json(recovery / "october/base/calibration.json")
    cal_id = hashlib.sha256(json.dumps(calibration, sort_keys=True).encode()).hexdigest()
    facility = read_json(recovery / "facility_cache/facdb.json")
    facility_impact.validate_snapshot(facility)
    refs = read_json(ROOT / "output/accessibility_v1/references.json")
    prep = ROOT / "output/preparation"
    for name, expected in refs["source_sha256"].items():
        verify_hash(prep / name, expected)
    demo = access.read_csv(prep / "tract_demographics.csv").set_index("GEOID")
    if not (cal_id == refs["calibration_id"] == freeze["complaint_calibration"]["id"]
            and facility["sha256"] == refs["facility_snapshot_id"] == freeze["impact"]["snapshot_id"]
            and access.reference_values(demo) == refs["references"] == freeze["accessibility"]["refs"]
            and refs["version"] == access.VERSION == freeze["candidate"]):
        raise ValueError("Frozen snapshot, reference or calibration identity mismatch")
    return freeze, facility, demo


def incident_ids(df):
    keys = df["unique_key"].astype("string")
    if keys.isna().any() or keys.str.strip().eq("").any() or not keys.is_unique or not keys.eq(keys.str.strip()).all():
        raise ValueError("Missing, duplicate or unnormalized incident IDs; investigate the raw snapshot")
    return set(keys)


def check_flags(df):
    hazard = boolean_flag(df.hazard_review_required)
    emergency = boolean_flag(df.emergency_review_required)
    bad = emergency & ~hazard
    if bad.any():
        raise ValueError(f"Emergency flag without hazard flag; investigate IDs {df.unique_key[bad].tolist()[:10]}")


def check_score(df):
    score = pd.to_numeric(df.priority_score, errors="raise")
    if score.isna().any() or not score.between(SCORE_MIN, SCORE_MAX).all():
        raise ValueError("Numerical score must be finite and in [1.0, 14.5]")
    replay = score_dataframe(df)
    if (df.priority_tier.isna().any() or not score.eq(replay.priority_score).all()
            or not df.priority_tier.eq(replay.priority_tier).all()):
        raise ValueError("Numerical score or tier disagrees with frozen feature values")


def check_stage(df, freeze, *, accessibility=False, operational=False):
    incident_ids(df)
    severity = freeze["severity"]["version"]
    weather = freeze["weather"]["version"]
    impact = freeze["impact"]["version"]
    expected = {"severity_profile":"v3", "feature_version":f"{severity}+{weather}+{impact}-baseline-1.5",
                "weather_version":weather, "impact_version":impact, "impact_baseline":1.5,
                "complaint_normalization":"citywide", "calibration_id":freeze["complaint_calibration"]["id"],
                "facility_snapshot_id":freeze["impact"]["snapshot_id"],
                "hazard_review_version":freeze["hazard"]["version"], "scoring_version":freeze["priority"]["version"]}
    if accessibility:
        expected.update(accessibility_version=freeze["candidate"], accessibility_method="equal_weight")
    if operational:
        expected["operational_review_version"] = freeze["operations"]["version"]
    for field, value in expected.items():
        if field not in df or df[field].isna().any() or not df[field].eq(value).all():
            raise ValueError(f"Frozen field mismatch: {field}")
    check_flags(df)
    check_score(df)


def reconcile(raw, scored, excluded):
    raw_ids, scored_ids, excluded_ids = map(incident_ids, (raw, scored, excluded))
    if scored_ids & excluded_ids or raw_ids != scored_ids | excluded_ids:
        raise ValueError("Scored and excluded IDs must partition all raw IDs exactly once")
