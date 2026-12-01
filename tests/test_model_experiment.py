import unittest
import pandas as pd
from clean_data import BOROUGHS
from compare_models import calibrations, verify_split

class ExperimentTests(unittest.TestCase):
    def test_calibration(self):
        frame = pd.DataFrame({"borough": list(BOROUGHS)})
        c = calibrations(frame)
        self.assertEqual(set(c), {"minmax", "neutral", "citywide"})
        self.assertEqual(set(c["neutral"].values()), {1.0})
        for method in c.values():
            self.assertEqual(set(method), set(BOROUGHS))
            self.assertTrue(all(0 <= v <= 2 for v in method.values()))

    def test_temporal_split(self):
        a = pd.DataFrame({"unique_key": ["1"], "created_date": pd.to_datetime(["2026-10-01"])})
        b = pd.DataFrame({"unique_key": ["2"], "created_date": pd.to_datetime(["2026-11-01"])})
        verify_split(a, b)
        with self.assertRaises(ValueError):
            verify_split(b, a)
        with self.assertRaises(ValueError):
            verify_split(a, b.assign(unique_key="1"))

if __name__ == "__main__":
    unittest.main()
