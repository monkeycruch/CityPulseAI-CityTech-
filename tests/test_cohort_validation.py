import hashlib
import json
import tempfile
import unittest
from datetime import date, datetime
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from cohort_validation import (NY, RESERVED, ROOT, check_flags, check_score, check_stage,
                               check_window, read_json, reconcile, verify_hash)
from scoring_formula import score_dataframe


class GuardTests(unittest.TestCase):
    def test_reservation_half_open_and_purpose(self):
        before = datetime(2026, 12, 12, 23, 59, 59, tzinfo=NY)
        after = datetime(2026, 12, 13, tzinfo=NY)
        with self.assertRaises(ValueError):
            check_window(*RESERVED, "validation", before)
        check_window(*RESERVED, "validation", after)
        for start, end, purpose in [
                (*RESERVED, "development"), (date(2026,12,5), date(2026,12,7), "development"),
                (date(2026,12,12), date(2026,12,14), "validation"),
                (date(2026,12,1), date(2026,12,6), "validation")]:
            with self.subTest(start=start, purpose=purpose), self.assertRaises(ValueError):
                check_window(start, end, purpose, after)
        check_window(date(2026,12,1), RESERVED[0], "development", before)
        check_window(RESERVED[1], date(2026,12,14), "development", after)

    def test_flags_reject_inconsistent_emergency(self):
        df = pd.DataFrame({"unique_key":["001"], "hazard_review_required":["False"],
                           "emergency_review_required":["True"], "priority_tier":["Low"]})
        with self.assertRaisesRegex(ValueError, "001"):
            check_flags(df)
        check_flags(df.assign(hazard_review_required="true"))
        with self.assertRaises(ValueError):
            check_flags(df.assign(emergency_review_required=None))

    def test_inclusive_score_range_and_replay(self):
        df = score_dataframe(pd.DataFrame({"severity":[1,5], "weather":[1,1.5],
                                          "complaints":[0,2], "impact":[0,3], "accessibility":[0,2]}))
        self.assertEqual(df.priority_score.tolist(), [1,14.5])
        check_score(df)
        for bad in [0.99, 14.51, float("inf"), float("nan")]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                check_score(df.assign(priority_score=bad))
        with self.assertRaisesRegex(ValueError, "disagrees"):
            check_score(df.assign(priority_tier="Medium"))

    def test_every_stage_identity_is_required(self):
        f = read_json(ROOT / "docs/operational-candidate-v1.json")
        row = dict(unique_key="1", severity=1., weather=1., impact=1.5, complaints=1., accessibility=1.,
                   hazard_review_required=False, emergency_review_required=False)
        expected = dict(severity_profile="v3", weather_version="era5-prior24h-heuristic-v1",
                        impact_version="facdb-hybrid-v1", impact_baseline=1.5, complaint_normalization="citywide",
                        feature_version="deterministic-proxy-v3-hazard-descriptors+era5-prior24h-heuristic-v1+facdb-hybrid-v1-baseline-1.5",
                        calibration_id=f["complaint_calibration"]["id"], facility_snapshot_id=f["impact"]["snapshot_id"],
                        hazard_review_version="descriptor-review-v1", scoring_version="311-v2-imad-thresholds-v1",
                        accessibility_method="equal_weight", accessibility_version="acs2024-tract-relative-v1",
                        operational_review_version="priority-or-hazard-review-v1")
        df = score_dataframe(pd.DataFrame([row | expected]))
        check_stage(df, f, accessibility=True, operational=True)
        for col in expected:
            with self.subTest(field=col), self.assertRaisesRegex(ValueError, col):
                check_stage(df.assign(**{col:"wrong"}), f, accessibility=True, operational=True)
        with self.assertRaisesRegex(ValueError, "facility_snapshot_id"):
            check_stage(df.drop(columns="facility_snapshot_id"), f)

    def test_id_partition_and_hash_mismatch(self):
        def frame(keys):
            return pd.DataFrame({"unique_key":keys})
        raw = frame(["01","02","03"])
        reconcile(raw, frame(["03","01"]), frame(["02"]))
        for scored, excluded in [(["01"],["02"]), (["01","02"],["02","03"]),
                                 (["01","01","03"],["02"]), (["01","04"],["02","03"])]:
            with self.assertRaises(ValueError):
                reconcile(raw, frame(scored), frame(excluded))
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"snapshot"
            p.write_bytes(b"modified")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                verify_hash(p, hashlib.sha256(b"original").hexdigest())


@unittest.skipUnless(find_spec("geopandas"), "Optional geospatial cohort runner")
class OrchestrationTests(unittest.TestCase):
    def test_missing_or_uninventoried_weather_has_no_network_fallback(self):
        import validate_cohort as c
        with tempfile.TemporaryDirectory() as tmp, patch("requests.get", side_effect=AssertionError("network access")):
            args = ((40.7,-74.), date(2026,2,1), date(2026,2,2), Path(tmp), {})
            with self.assertRaisesRegex(ValueError, "fingerprint"):
                c.cached_weather(*args)
            with self.assertRaisesRegex(ValueError, "readiness inventory"):
                c.cached_weather(*args, ready_files=set())

    def test_archived_import_rejects_bad_flags_before_comparison(self):
        import validate_cohort as c
        f = read_json(ROOT / "docs/operational-candidate-v1.json")
        df = pd.DataFrame([dict(unique_key="001", hazard_review_required=False, emergency_review_required=True,
            severity_profile="v3", feature_version="deterministic-proxy-v3-hazard-descriptors+era5-prior24h-heuristic-v1+facdb-hybrid-v1-baseline-1.5",
            weather_version=f["weather"]["version"], impact_version=f["impact"]["version"], impact_baseline=1.5,
            complaint_normalization="citywide",calibration_id=f["complaint_calibration"]["id"],
            facility_snapshot_id=f["impact"]["snapshot_id"], hazard_review_version=f["hazard"]["version"],
            scoring_version=f["priority"]["version"], priority_tier="Low", priority_score=5.)])
        with self.assertRaisesRegex(ValueError,"Emergency flag without hazard"):
            c.verify_archived_hybrid(df, df, f)

    def test_seal_checked_before_input_io(self):
        import validate_cohort as c
        with patch.object(c, "checkpoint", side_effect=AssertionError("opened inputs")):
            for start, end, purpose in [(*RESERVED, "development"), (*RESERVED, "research"),
                    (date(2026,12,5), date(2026,12,14), "development"),
                    (date(2026,12,7), date(2026,12,8), "validation")]:
                with self.subTest(start=start, purpose=purpose), self.assertRaises(ValueError):
                    c.run(start, end, purpose, None, None, None, None)

    def test_readiness_and_dates(self):
        import validate_cohort as c
        with self.assertRaisesRegex(ValueError, "readiness"):
            c.check_readiness({}, RESERVED[1], datetime(2026,12,14,tzinfo=NY), None, {})
        record = {"retrieved_utc":"2026-12-13T06:00:00+00:00",
                  "readiness":{"available_utc":"2026-12-13T06:20:00+00:00","era5_files":["missing.json"]}}
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            c.check_readiness(record, RESERVED[1], datetime(2026,12,14,tzinfo=NY), ROOT, {})
        with self.assertRaises(ValueError):
            c.check_dates(pd.DataFrame({"created_date":["2026-03-16"]}), date(2026,3,1), date(2026,3,16))

    def test_new_cohort_preserves_every_unscored_row(self):
        import geopandas as gpd
        from shapely.geometry import box
        import validate_cohort as c
        from ingest_311 import URL
        base = ROOT / "output"
        base.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=base) as tmp:
            root = Path(tmp)
            raw = pd.DataFrame({"unique_key":["0001","0002"], "created_date":["2026-02-03"]*2,
                                "latitude":["","bad"], "longitude":["","-73.9"], "borough":["Queens"]*2,
                                "complaint_type":["Street Condition"]*2, "descriptor":["Cave-in","Pothole"]})
            raw.to_csv(root/"raw.csv",index=False)
            source = root/"source.json"
            metadata = dict(source=URL, start="2026-02-03", end_exclusive="2026-02-04", records=2,
                            sha256=c.access.digest(root/"raw.csv"))
            assets = root/"manifest.json"
            def pin_snapshot(*extra):
                metadata["sha256"] = c.access.digest(root/"raw.csv")
                source.write_text(json.dumps(metadata))
                files = {p.relative_to(root).as_posix():c.access.digest(p)
                         for p in (source, root/"raw.csv", *extra)}
                assets.write_text(json.dumps({"files":files}))
                return c.access.digest(assets)
            digest = pin_snapshot()
            demo = pd.DataFrame({"borough":["Queens"], "age65_pct":[10.], "disability_pct":[5.]},index=["36081000100"])
            polys = gpd.GeoDataFrame({"STATEFP":["36"],"COUNTYFP":["081"],"GEOID":demo.index},
                                     geometry=[box(-74,40,-73,41)], crs=4326)
            with patch.object(c,"checkpoint",return_value=({},None,demo)), patch.object(c.gpd,"read_file",return_value=polys):
                args = (date(2026,2,3), date(2026,2,4), "development", source, assets)
                result = c.run(*args, digest, root/"result")
                before = set(root.iterdir())
                original_writer = pd.DataFrame.to_csv
                def fail_mid_publication(frame, path, **options):
                    if path.name == "excluded.csv":
                        self.assertTrue((path.parent/"scored_queue.csv").is_file())
                        self.assertFalse((root/"failed").exists())
                        raise OSError("simulated disk failure")
                    return original_writer(frame, path, **options)
                with patch.object(pd.DataFrame, "to_csv", fail_mid_publication), self.assertRaises(OSError):
                    c.run(*args, digest, root/"failed")
                self.assertEqual(set(root.iterdir()), before)
                with self.assertRaisesRegex(ValueError, "fresh output"):
                    c.run(*args, digest, root/"result")
                for name, expected in result["output_sha256"].items():
                    self.assertEqual(c.access.digest(root/"result"/name), expected)

                # All manifests say February, but a single synthetic row falls in the reservation.
                archive = root/"impact/impact_scored.csv"
                archive.parent.mkdir()
                mixed = raw.copy()
                mixed.loc[1,"created_date"] = "2026-12-06T00:00:00"
                for path in (archive, root/"raw.csv"):
                    mixed.to_csv(path, index=False)
                    digest = pin_snapshot(archive)
                    with self.subTest(path=path.name), patch.object(c.gpd, "read_file",
                            side_effect=AssertionError("reached spatial scoring")), patch.object(c.access,
                            "read_csv", side_effect=AssertionError("parsed archived payload")), self.assertRaisesRegex(
                            ValueError, "creation timestamps"):
                        c.run(*args, digest, root/"rejected")
                    self.assertFalse((root/"rejected").exists())
            self.assertEqual([result[k] for k in ("raw","scored","excluded","excluded_hazards","emergency_flags")],
                             [2,0,2,1,1])
            saved = pd.read_csv(root/"result/excluded.csv",dtype="string",keep_default_na=False)
            self.assertEqual(saved.unique_key.tolist(), ["0001","0002"])
            self.assertEqual(saved.latitude.tolist(), ["","bad"])
            self.assertNotIn("priority_score", saved)
