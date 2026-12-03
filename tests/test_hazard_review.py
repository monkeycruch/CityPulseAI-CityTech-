import tempfile
import unittest
from pathlib import Path
import pandas as pd
from hazard_review import screen, review_queue, export, URGENT, REVIEW
from feature_engineering import HAZARD_SEVERITY
from scoring_formula import score_dataframe

def fixture():
    descriptors = list(URGENT) + list(REVIEW) + ["Pothole", None, " "]
    return pd.DataFrame({
        "unique_key": [str(i+1) for i in range(len(descriptors))],
        "descriptor": descriptors,
        "borough": "Manhattan",
        "created_date": "2026-11-01T12:00:00",
        "priority_score": 5.0,
        "priority_tier": "Low",
        "source_status": "Closed",
        "severity": 1.0, "weather": 1.0, "impact": 2.0,
        "complaints": 1.0, "accessibility": 1.0
    })

class HazardReviewTests(unittest.TestCase):
    def test_rules_and_missing(self):
        self.assertEqual(set(URGENT) | set(REVIEW), set(HAZARD_SEVERITY))
        df = fixture()
        df.loc[0, "descriptor"] = " LAMPPOST WIRE EXPOSED "
        out = screen(df)
        self.assertEqual(out.emergency_review_required.sum(), 4)
        self.assertEqual(out.hazard_review_required.sum(), 8)
        self.assertEqual(out.hazard_review_level.tolist(),
            ["urgent_review"]*4 + ["hazard_review"]*4 +
            ["no_rule_match", "descriptor_missing", "descriptor_missing"])
        pd.testing.assert_frame_equal(out[df.columns], df)

    def test_independent_of_score(self):
        df = fixture()
        before = screen(df)
        after = screen(score_dataframe(df.assign(weather=1.5, severity=5.0)))
        for col in ["hazard_review_required", "emergency_review_required",
                    "hazard_review_level", "hazard_review_reason"]:
            pd.testing.assert_series_equal(before[col], after[col])
        self.assertTrue((before.priority_tier == "Low").all())
        self.assertEqual(len(review_queue(before)), 8)
        self.assertTrue(review_queue(before).iloc[:4].emergency_review_required.all())

    def test_export(self):
        with tempfile.TemporaryDirectory() as directory:
            summary = export(fixture(), directory)
            self.assertEqual(summary["flagged_below_high"], 8)
            self.assertEqual(summary["review_levels"]["urgent_review"], 4)
            self.assertEqual(len(pd.read_csv(Path(directory) / "review_queue.csv")), 8)
            self.assertEqual(len(pd.read_csv(Path(directory) / "review_scored.csv")), 11)

    def test_reject_duplicate_ids(self):
        df = fixture()
        with self.assertRaises(ValueError):
            screen(pd.concat([df, df]))

if __name__ == "__main__":
    unittest.main()
