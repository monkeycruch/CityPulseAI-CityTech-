import unittest
from importlib.util import find_spec

import pandas as pd

if find_spec("geopandas") is None:
    raise unittest.SkipTest("Optional tract tests require requirements-geo.txt")

import geopandas as gpd
from shapely.geometry import box

from prepare_tracts import derive, match_incidents


class TractPreparationTests(unittest.TestCase):
    def test_estimate_and_moe_availability_are_independent(self):
        raw = pd.DataFrame({"B01001_E001": [100, 0, 100, 100], "B01001_M001": [8]*4,
                            "B01001_E020": [12, 0, -666666666, 12],
                            "B01001_M020": [4, 4, 4, -999999999]})
        out = derive(raw, "B01001", [20])
        self.assertEqual(out.age65_pct.iloc[0], 12)
        self.assertAlmostEqual(out.age65_pct_moe_derived.iloc[0], (16 - (.12*8)**2)**.5)
        self.assertTrue(out.age65_pct.iloc[1:3].isna().all())
        self.assertEqual(out.age65_pct.iloc[3], 12)
        self.assertTrue(pd.isna(out.age65_pct_moe_derived.iloc[3]))
        self.assertEqual(out.B01001_E020.iloc[2], -666666666)

    def test_zero_cell_margins_and_negative_radicand(self):
        raw = pd.DataFrame({"B01001_E001": [100], "B01001_M001": [80],
                            "B01001_E020": [20], "B01001_M020": [3],
                            "B01001_E021": [0], "B01001_M021": [2],
                            "B01001_E022": [0], "B01001_M022": [4]})
        out = derive(raw, "B01001", [20, 21, 22]).iloc[0]
        self.assertEqual(out.age65_count_moe_derived, 5)
        self.assertTrue(out.age65_ratio_fallback)
        self.assertAlmostEqual(out.age65_pct_moe_derived, (25 + 16**2)**.5)

    def test_boundary_candidates_duplicates_and_missing_values(self):
        ids = ["36005000100", "36047000100"]
        polys = gpd.GeoDataFrame({"GEOID": ids}, geometry=[box(0,0,1,1), box(1,0,2,1)], crs=4326)
        demo = pd.DataFrame({"age65_pct": [12., 0.], "disability_pct": [8., None]}, index=ids)
        rows = pd.DataFrame({"unique_key": ["a","b","b","c","d"], "latitude": [.5,.5,.5,4,None],
                             "longitude": [.5,1,1.5,4,0], "borough": ["Bronx"]*5})
        out = match_incidents(rows, polys, demo)
        self.assertEqual(out.match_status.tolist(), ["matched","ambiguous","matched","unmatched","invalid_coordinates"])
        self.assertEqual(out.candidate_geoids.iloc[1], "|".join(ids))
        self.assertTrue(pd.isna(out.GEOID.iloc[1]))
        self.assertEqual(out.duplicate_incident.sum(), 2)
        self.assertTrue(out.borough_mismatch.iloc[2])
        self.assertEqual(out.age65_pct.iloc[2], 0)
        self.assertTrue(out.missing_demographics.iloc[2])
