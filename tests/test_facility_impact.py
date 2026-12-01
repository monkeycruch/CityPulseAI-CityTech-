import tempfile
import unittest
from pathlib import Path
import numpy as np
import pandas as pd
from facility_impact import (RULES, URL, WHERE, digest, distance_factor, nearest,
                             prepare_facilities, enrich, export, load_snapshot)

def snapshot():
    records = [{"uid": str(i+1), "facname": category, "boro": "QUEENS",
                "latitude": 40.7, "longitude": -73.9, "facgroup": group,
                "facsubgrp": subgroups[0], "factype": "test"}
               for i, (category,(group,subgroups,_)) in enumerate(RULES.items())]
    return {"source":URL, "where":WHERE, "retrieved_utc":"2026-12-01T00:00:00Z",
            "records":records,"record_count":len(records),"sha256":digest(records)}

def incidents():
    return pd.DataFrame([{"unique_key":"1","latitude":40.7,"longitude":-73.9,
        "borough":"Brooklyn","severity":4., "weather":1., "impact":1.8,
        "complaints":.95,"accessibility":1.1,"priority_score":7.85,
        "priority_tier":"High","days_to_311_closure":2.,
        "hazard_review_required":True,"emergency_review_required":True}])

class FacilityImpactTests(unittest.TestCase):
    def test_distance_boundaries(self):
        np.testing.assert_array_equal(distance_factor([0,200,200.01,400,400.01,500,500.01]),
                                      [1,1,.5,.5,.25,.25,0])
        with self.assertRaises(ValueError):
            distance_factor([float("nan")])

    def test_nearest(self):
        a = incidents()
        f = pd.DataFrame({"latitude":[40.71,40.7], "longitude":[-73.9,-73.9]})
        d,i = nearest(a,f)
        self.assertEqual(i.tolist(),[1])
        self.assertAlmostEqual(d[0],0.)

    def test_preserves_features(self):
        df = incidents()
        out, audit = enrich(df,snapshot())
        self.assertEqual(out.impact.iloc[0],3.)
        self.assertEqual(out.impact_borough.iloc[0],1.8)
        self.assertEqual(out.priority_score.iloc[0],9.05)
        self.assertEqual(out.priority_tier.iloc[0],"Critical")
        for col in ["severity","weather","complaints","accessibility",
                    "hazard_review_required","emergency_review_required"]:
            pd.testing.assert_series_equal(df[col],out[col])
        self.assertEqual(audit.usable_records.sum(),4)

    def test_invalid_coverage(self):
        records = snapshot()["records"]
        records[0]["latitude"] = None
        with self.assertRaises(ValueError):
            prepare_facilities(records)
        with self.assertRaises(ValueError):
            enrich(incidents().assign(latitude=0),snapshot())

    def test_export_and_cache(self):
        import json
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            cache=root/"snapshot.json"
            cache.write_text(json.dumps(snapshot()),encoding="utf-8")
            s=load_snapshot(cache)
            summary=export(incidents(),s,root/"results")
            self.assertEqual(summary["records"],1)
            self.assertEqual(summary["changed_tiers"],1)
            self.assertEqual(summary["usable_facilities"],4)
            self.assertTrue((root/"results"/"fairness.csv").exists())
            s["records"][0]["latitude"]=0
            cache.write_text(json.dumps(s),encoding="utf-8")
            with self.assertRaises(ValueError):
                load_snapshot(cache)

if __name__ == "__main__":
    unittest.main()
