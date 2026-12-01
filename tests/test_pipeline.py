import json
import tempfile
import unittest
from pathlib import Path
import pandas as pd
from clean_data import clean_311, BOROUGHS
from feature_engineering import calibrate_complaints, engineer_features, POP, WEIGHTS
from fairness import fairness_report
from run_pipeline import run

def fixture():
    return pd.DataFrame([{"unique_key":str(i+1),"created_date":"2026-01-01T00:00:00",
        "closed_date":"2026-01-03T00:00:00" if i==0 else None,
        "complaint_type":"Pothole","borough":b,"latitude":40.7,"longitude":-73.9,
        "status":"Closed" if i==0 else "Open"} for i,b in enumerate(BOROUGHS)])

class PipelineTests(unittest.TestCase):
    def test_clean(self):
        raw = fixture()
        bad = raw.iloc[[0]].assign(unique_key="999", latitude=0)
        df = clean_311(pd.concat([raw,raw.iloc[[0]],bad]))
        self.assertEqual(len(df),5)
        self.assertEqual(df.iloc[0].source_status,"Closed")
        self.assertEqual(df.iloc[0].days_to_311_closure,2)
        self.assertTrue(pd.isna(df.iloc[1].days_to_311_closure))

    def test_clean_reprocessed_csv(self):
        original = clean_311(fixture())
        reprocessed = clean_311(original)
        pd.testing.assert_series_equal(original["source_status"], reprocessed["source_status"])
        pd.testing.assert_series_equal(original["days_to_311_closure"], reprocessed["days_to_311_closure"])

    def test_stable_scores(self):
        clean = clean_311(fixture())
        cal = calibrate_complaints(clean)
        full = engineer_features(clean,cal)
        one = engineer_features(clean.iloc[[0]],cal)
        self.assertEqual(full.iloc[0].priority_score,one.iloc[0].priority_score)
        self.assertEqual(full.iloc[0].priority_tier,one.iloc[0].priority_tier)

    def test_pothole_descriptor(self):
        raw = pd.concat([fixture().iloc[[0]].assign(unique_key=str(i+10),
                         complaint_type="Street Condition", descriptor=d)
                         for i, d in enumerate(["Pothole", " pothole ", "Cave-in", None])],
                        ignore_index=True)
        clean = clean_311(raw)
        scored = engineer_features(clean, {b: 0.5 for b in BOROUGHS})
        self.assertEqual(scored.severity.tolist(), [4., 4., 3., 3.])
        self.assertAlmostEqual(scored.iloc[0].priority_score - scored.iloc[2].priority_score, 1.4)

    def test_hazard_severity_v3(self):
        cases = [
            ("Street Light Condition", " Lamppost Wire Exposed ", 1., 5.),
            ("Street Light Condition", "WOOD POLE WIRES EXPOSED", 1., 5.),
            ("Street Light Condition", "Lamppost Knocked Down", 1., 5.),
            ("Street Condition", "Cave-in", 3., 5.),
            ("Street Light Condition", "Lamppost Leaning", 1., 4.),
            ("Street Light Condition", "Fixture/Luminaire Hanging", 1., 4.),
            ("Sidewalk Condition", "Sidewalk Collapsed", 2., 4.),
            ("Street Condition", "Plate Condition - Open", 3., 4.),
            ("Street Condition", "Pothole", 4., 4.),
            ("Sidewalk Condition", "Broken Sidewalk", 2., 2.),
            ("Street Light Condition", None, 1., 1.),
        ]
        raw = pd.concat([fixture().iloc[[0]].assign(unique_key=str(i+10),
                         complaint_type=t, descriptor=d)
                         for i, (t, d, _, _) in enumerate(cases)], ignore_index=True)
        df = clean_311(raw)
        cal = {b: 1.0 for b in BOROUGHS}
        before = engineer_features(df, cal)
        after = engineer_features(df, cal, "v3")
        self.assertEqual(before.severity.tolist(), [x[2] for x in cases])
        self.assertEqual(after.severity.tolist(), [x[3] for x in cases])
        self.assertEqual(set(after.severity_profile), {"v3"})
        for name in ["unique_key", "weather", "impact", "complaints", "accessibility"]:
            pd.testing.assert_series_equal(before[name], after[name])
        self.assertTrue((after.priority_score >= before.priority_score).all())
        self.assertNotEqual(before.feature_version.iloc[0], after.feature_version.iloc[0])
        with self.assertRaises(ValueError):
            engineer_features(df, cal, "unknown")

    def test_severity_profile_export(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            first = run(fixture(), root / "first", normalization="citywide")
            second = run(fixture(), root / "second", root / "first" / "calibration.json",
                         severity_profile="v3")
            self.assertEqual(first["calibration_id"], second["calibration_id"])
            self.assertEqual(second["severity_profile"], "v3")
            self.assertEqual(second["feature_version"], "deterministic-proxy-v3-hazard-descriptors")
            scored = pd.read_csv(root / "second" / "citypulse_real_311_scored.csv")
            self.assertEqual(set(scored.severity_profile), {"v3"})
            self.assertEqual(set(scored.feature_version), {second["feature_version"]})

    def test_fairness_missing(self):
        df = engineer_features(clean_311(fixture()),calibrate_complaints(clean_311(fixture())))
        out = fairness_report(df[df.borough!="Manhattan"])
        self.assertTrue(out.priority_dir.isna().all())

    def test_citywide_calibration(self):
        df = clean_311(fixture())
        rates = {b: 10000 * WEIGHTS[b] / POP[b] for b in BOROUGHS}
        city = sum(10000 * WEIGHTS[b] for b in BOROUGHS) / sum(POP.values())
        expected = {b: round(min(2.0, rates[b] / city), 2) for b in BOROUGHS}
        self.assertEqual(calibrate_complaints(df, "citywide"), expected)
        self.assertEqual(calibrate_complaints(df), calibrate_complaints(df, "minmax"))
        with self.assertRaises(ValueError):
            calibrate_complaints(df, "unknown")

    def test_frozen_normalization(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            first = run(fixture(), root / "first", normalization="citywide")
            cal = root / "first" / "calibration.json"
            second = run(fixture(), root / "second", cal)
            self.assertEqual(first["calibration_id"], second["calibration_id"])
            self.assertEqual(second["complaint_normalization"], "citywide")
            with self.assertRaises(ValueError):
                run(fixture(), root / "wrong", cal, normalization="minmax")
            legacy = root / "legacy.json"
            meta = json.loads(cal.read_text())
            meta.pop("normalization")
            meta["complaint_scores"] = calibrate_complaints(clean_311(fixture()))
            legacy.write_text(json.dumps(meta))
            self.assertEqual(run(fixture(), root / "legacy", legacy)["complaint_normalization"], "minmax")

    def test_export(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            first=run(fixture(),root/"first")
            second=run(fixture(),root/"second",root/"first"/"calibration.json")
            self.assertEqual(first["calibration_id"],second["calibration_id"])
            self.assertTrue((root/"first"/"fairness.csv").exists())
            self.assertEqual(first["valid_records"],5)

if __name__=="__main__":
    unittest.main()
