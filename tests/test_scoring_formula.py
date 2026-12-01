"""Regression tests for CityPulse 311 scoring."""
import unittest
import math
import pandas as pd
from scoring_formula import assign_tier, score_incident, score_dataframe

class ScoringTests(unittest.TestCase):
    def test_score(self):
        self.assertEqual(score_incident(4, 1.3, 2.5, 1.8, 1.5), 11.0)
        self.assertEqual(score_incident(1, 1, 0, 0, 0), 1)
        self.assertEqual(score_incident(5, 1.5, 3, 2, 2), 14.5)

    def test_boundaries(self):
        for score, expected in [(6.62, "Low"), (6.63, "Medium"),
                                (7.41, "Medium"), (7.42, "High"),
                                (8.13, "High"), (8.14, "Critical")]:
            with self.subTest(score=score):
                self.assertEqual(assign_tier(score), expected)

    def test_invalid_scalar(self):
        for severity in [0, 6, float("nan"), float("inf")]:
            with self.subTest(severity=severity):
                with self.assertRaises(ValueError):
                    score_incident(severity, 1, 0, 0, 0)
        with self.assertRaises(ValueError):
            assign_tier(float("nan"))

    def test_batch_and_original(self):
        df = pd.DataFrame({"severity": [2, 4], "weather": [1, 1.5],
                           "impact": [1, 1], "complaints": [1, 1],
                           "accessibility": [0, 1]})
        result = score_dataframe(df)
        self.assertEqual(result["priority_score"].tolist(), [4, 9])
        self.assertEqual(result["priority_tier"].tolist(), ["Low", "Critical"])
        self.assertNotIn("priority_score", df.columns)

    def test_batch_invalid(self):
        row = {"severity": 2, "weather": 1, "impact": 1,
               "complaints": 1, "accessibility": 0}
        for name, value in [("severity", 6), ("weather", float("nan")),
                            ("complaints", -1), ("impact", float("inf"))]:
            with self.subTest(name=name, value=value):
                with self.assertRaises(ValueError):
                    score_dataframe(pd.DataFrame([{**row, name: value}]))
        with self.assertRaises(ValueError):
            score_dataframe(pd.DataFrame([{"severity": 2}]))

if __name__ == "__main__":
    unittest.main()
