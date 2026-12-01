import json
import tempfile
import unittest
from pathlib import Path
import pandas as pd
from clean_data import clean_311, BOROUGHS
from feature_engineering import calibrate_complaints, engineer_features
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

    def test_fairness_missing(self):
        df = engineer_features(clean_311(fixture()),calibrate_complaints(clean_311(fixture())))
        out = fairness_report(df[df.borough!="Manhattan"])
        self.assertTrue(out.priority_dir.isna().all())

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
