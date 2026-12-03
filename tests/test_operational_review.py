import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from coordinate_audit import axis_status
from operational_review import classify, counts, export


def fixture():
    return pd.DataFrame({"unique_key": ["001","002","003","004","005"],
                         "priority_score": [6.0, 6.63, 7.42, 8.14, 7.3],
                         "priority_tier": ["Low","Medium","High","Critical","Medium"],
                         "hazard_review_required": [False,True,False,True,False],
                         "emergency_review_required": [False,False,False,True,False],
                         "accessibility": [1.,.7,1.,1.2,.9], "week": "example"})


class OperationalTests(unittest.TestCase):
    def test_union_reasons_and_original_columns(self):
        df = fixture()
        out = classify(df)
        pd.testing.assert_frame_equal(out[df.columns], df)
        self.assertEqual(out.operational_review_required.tolist(), [False,True,True,True,False])
        self.assertEqual(out.operational_review_reason.tolist(),
                         ["no_trigger","hazard_flag","high_or_critical","high_or_critical_and_hazard","no_trigger"])
        self.assertEqual(counts(out)["operational_review"], 3)
        self.assertEqual(counts(out)["emergency_review"], 1)
        self.assertEqual(df.columns.tolist(), fixture().columns.tolist())

    def test_csv_booleans_and_independent_emergency_flag(self):
        df = fixture().assign(hazard_review_required=["False","true","FALSE"," TRUE ","false"])
        df.loc[0,"emergency_review_required"] = True
        out = classify(df)
        self.assertFalse(out.operational_review_required.iloc[0])
        self.assertTrue(out.emergency_review_required.iloc[0])
        self.assertTrue(out.operational_review_required.iloc[1])

    def test_reject_invalid_or_missing_inputs(self):
        for field, value in [("priority_score",np.inf),("priority_score",np.nan),
                             ("priority_tier","Critical"),("priority_tier",None),
                             ("hazard_review_required","unknown"),("emergency_review_required",None),
                             ("unique_key","002"),("unique_key","")]:
            with self.subTest(field=field, value=value):
                df = fixture().astype({field: "object"})
                df.loc[0,field] = value
                with self.assertRaises(ValueError):
                    classify(df)

    def test_exports_and_idempotent_classification(self):
        df = fixture()
        pd.testing.assert_frame_equal(classify(classify(df)), classify(df))
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)/"results"
            export(df,dest)
            def ids(name):
                return pd.read_csv(dest/name, dtype={"unique_key":"string"}).unique_key.tolist()
            self.assertEqual(ids("review_queue.csv"), ["002","003","004"])
            self.assertEqual(ids("hazard_only.csv"), ["002"])
            self.assertEqual(ids("review_scored.csv"), df.unique_key.tolist())

    def test_axis_status_preserves_missing_and_malformed_distinction(self):
        tokens = pd.Series(["",None,"  ","bad","91","-90","40.7","NaN","-inf"])
        self.assertEqual(axis_status(tokens,90).tolist(),
                         ["missing","missing","missing","nonnumeric","out_of_range","valid","valid","nonfinite","nonfinite"])
