"""Synthetic helper checks and acceptance tests requiring the two approved local archives."""
import asyncio
import csv
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

from demo_api.catalog import Catalog, ROOT, MANIFEST, WEEKS, dir_reason, incident, verified
from demo_api.main import app


class SyntheticDemoTests(unittest.TestCase):
    def test_unavailable_dir_reasons(self):
        for borough, manhattan, urgent, reason in [
            (12,0,0,"no_manhattan_scored_incidents"), (3,10,0,"zero_manhattan_urgent_rate"),
            (0,10,1,"no_borough_scored_incidents")]:
            self.assertEqual(dir_reason(dict(dir=None,scored=borough,manhattan_scored=manhattan,manhattan_urgent=urgent)),reason)

    def test_unscored_fields_and_markup_are_data(self):
        descriptor = "<b>Fixture descriptor</b>"
        row = incident(dict(unique_key="0005", descriptor=descriptor, latitude="  invalid  ",longitude="",
                            latitude_status="nonnumeric",longitude_status="missing"),"week2",False)
        self.assertEqual((row["latitude_token"],row["longitude_token"]),("  invalid  ",""))
        self.assertEqual(row["unique_key"],"0005")
        self.assertEqual(row["descriptor"],descriptor)
        for key in ("priority_score","priority_tier","accessibility","coordinates"):
            self.assertIsNone(row[key])

    def test_hash_failure(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"manifest.json"
            path.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError,"fingerprint mismatch"):
                verified(path,hashlib.sha256(b"approved").hexdigest())


class SampleModeTests(unittest.IsolatedAsyncioTestCase):
    async def test_portable_catalog_and_source_isolation(self):
        with patch.object(app.state, "sample", True, create=True), patch("demo_api.main.Catalog", side_effect=AssertionError):
            async with app.router.lifespan_context(app), httpx.AsyncClient(
                base_url="http://127.0.0.1", transport=httpx.ASGITransport(app=app), trust_env=False
            ) as client:
                async def get(path):
                    response = await client.get("/api/v1/" + path)
                    response.raise_for_status()
                    self.assertEqual(response.headers["X-CityPulse-Data-Kind"], "synthetic")
                    return response.json()

                self.assertEqual((await get("cohorts"))["cohorts"], ["sample"])
                self.assertEqual((await client.get("/api/v1/cohorts/week1/metrics")).status_code, 404)
                provenance = await get("cohorts/sample/provenance")
                self.assertEqual(provenance["sample_sha256"], hashlib.sha256((ROOT/"demo_api/sample.json").read_bytes()).hexdigest())
                records = (await get("cohorts/sample/incidents"))["items"]
                metrics = (await get("cohorts/sample/metrics"))["workload"]
                self.assertEqual(metrics["raw"], len(records))
                self.assertEqual(metrics["scored"], len((await get("cohorts/sample/map"))["features"]))
                self.assertTrue((await get("geography"))["features"])
                self.assertTrue(any(r["missing_estimate_fallback"] for r in records))
                excluded, = (await get("cohorts/sample/exclusions?hazard=true"))["items"]
                self.assertIsNone(excluded["priority_score"])
                self.assertIsNone(excluded["priority_tier"])
                self.assertTrue(excluded["emergency_review_required"])
                self.assertEqual(metrics["scored_reviews"], (await get("cohorts/sample/reviews"))["total"])
                for trigger, emergency, ids in [
                    ("hazard_flag","false",["0003"]), ("high_or_critical","false",["0001"]),
                    ("high_or_critical_and_hazard","true",["0002"]), ("hazard_flag","true",[])
                ]:
                    page = await get(f"cohorts/sample/reviews?trigger={trigger}&emergency={emergency}")
                    self.assertEqual((page["total"], [r["unique_key"] for r in page["items"]]), (len(ids), ids))


class ArchivedDemoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runner = asyncio.Runner()
        cls.lifespan = app.router.lifespan_context(app)
        cls.runner.run(cls.lifespan.__aenter__())
        cls.client = httpx.AsyncClient(base_url="http://127.0.0.1", transport=httpx.ASGITransport(app=app),trust_env=False)

    @classmethod
    def tearDownClass(cls):
        cls.runner.run(cls.client.aclose())
        cls.runner.run(cls.lifespan.__aexit__(None,None,None))
        cls.runner.close()

    def get(self, path):
        return self.runner.run(self.client.get(path))

    def pages(self, kind, **params):
        items, cursor = [], None
        while True:
            if cursor:
                params["cursor"] = cursor
            response = self.runner.run(self.client.get("/api/v1/cohorts/combined/"+kind,
                                                       params=dict(limit=997,**params)))
            self.assertEqual(response.status_code,200)
            page = response.json()
            items.extend(page["features" if kind=="map" else "items"])
            cursor = page["next_cursor"]
            if not cursor:
                self.assertEqual(len(items),page["total"])
                return items

    def test_approved_totals_and_allocation(self):
        m = self.get("/api/v1/cohorts/combined/metrics").json()["workload"]
        expected = dict(raw=6156,scored=5283,excluded=873,urgent=1336,scored_reviews=1340,excluded_hazards=16,
                        triggered_reviews=1356,hazard_flags=495,emergency_flags=421)
        self.assertEqual({k:m[k] for k in expected},expected)
        rows = self.get("/api/v1/cohorts/combined/allocation").json()["items"]
        bronx = next(r for r in rows if r["borough"]=="Bronx")
        self.assertEqual((bronx["dir_fraction"],bronx["dir_status"]),("39591/49513","below_0.80"))
        self.assertAlmostEqual(bronx["dir"],0.799608,6)
        for week,scored in (("week1",2674),("week2",2609)):
            self.assertEqual(self.get(f"/api/v1/cohorts/{week}/metrics").json()["workload"]["scored"],scored)

    def test_pagination_membership_and_map_coverage(self):
        records = self.pages("incidents")
        self.assertEqual(len({r["unique_key"] for r in records}),6156)
        scored = {r["unique_key"]:r for r in records if r["status"]=="scored"}
        reviews = self.pages("reviews")
        self.assertEqual({r["unique_key"] for r in reviews},
            {k for k,r in scored.items() if r["priority_tier"] in ("High","Critical") or r["hazard_review_required"]})
        excluded = self.pages("exclusions",hazard="true")
        self.assertEqual(len(excluded),16)
        self.assertTrue(all(r["priority_score"] is None and r["priority_tier"] is None for r in excluded))
        points = self.pages("map")
        self.assertEqual({p["id"] for p in points},set(scored))
        self.assertTrue(all(p["geometry"]["coordinates"]==scored[p["id"]]["coordinates"] for p in points))
        self.assertEqual(len(self.pages("map",tier="Critical")),762)
        key = reviews[0]["unique_key"]
        detail = self.get(f"/api/v1/cohorts/combined/incidents/{key}/score").json()
        self.assertEqual(detail,reviews[0])
        other = "week1" if detail["cohort"]=="week2" else "week2"
        self.assertEqual(self.get(f"/api/v1/cohorts/{other}/incidents/{key}").status_code,404)

    def test_allowlists_readonly_and_bad_cursors(self):
        path = "/api/v1/cohorts/combined/incidents"
        token = self.get(path+"?limit=1").json()["next_cursor"]
        for url in (path+"?cursor=bad",path+"?cursor=%C3%A9",path+"?limit=1001",path+"?limit=0",
                    path+"?tier=unknown",path+"?path=raw.csv","/api/v1/cohorts/december/incidents",
                    "/api/v1/cohorts/sample/incidents","/api/v1/cohorts/week2/incidents?cursor="+token,path+"?tier=High&cursor="+token,
                    "/api/v1/cohorts/combined/reviews?cursor="+token,"/ui/%2e%2e%2fdocs%2fpipeline-v2.md",
                    "/api/v1/cohorts/%2e%2e%2foutput/incidents"):
            self.assertIn(self.get(url).status_code,(404,422),url)
        self.assertEqual(self.runner.run(self.client.post(path)).status_code,405)
        self.assertEqual(self.runner.run(self.client.get("/",headers={"Host":"external.invalid"})).status_code,400)
        self.assertIn("script-src 'self'",self.get("/").headers["content-security-policy"])

    def test_incident_selection_and_sort(self):
        path = "/api/v1/cohorts/combined/incidents"
        def page(**params):
            return self.runner.run(self.client.get(path,params=params))
        first = page(limit=1).json()
        row = first["items"][0]
        for key,value in dict(q="a",borough="Queens",tier="Critical",trigger="hazard_flag",
                              emergency=False,min_score=1,max_score=14.5,sort="score_asc",limit=2).items():
            with self.subTest(key=key):
                self.assertEqual(page(**dict({"limit":1,"cursor":first["next_cursor"]},**{key:value})).status_code,422)
        filters = dict(q=row["descriptor"].swapcase(),borough=row["borough"].title(),tier=row["priority_tier"],
                       trigger=row["operational_review_reason"],emergency=row["emergency_review_required"],
                       min_score=row["priority_score"],max_score=row["priority_score"],sort="id_desc")
        matches = page(**filters).json()["items"]
        self.assertIn(row,matches)
        ids = [r["unique_key"] for r in matches]
        self.assertEqual(ids,sorted(ids,reverse=True))
        self.assertEqual(page(q=row["unique_key"]).json()["items"],[row])
        self.assertEqual(page(tier="Unscored",min_score=1).json()["total"],0)
        self.assertEqual(page(tier="Unscored",trigger="hazard_flag").json()["total"],16)
        self.assertEqual(page(min_score=9,max_score=8).status_code,422)
        asc = page(sort="score_asc",limit=100).json()["items"]
        self.assertEqual(asc,sorted(asc,key=lambda r:(r["priority_score"],r["unique_key"])))

    def test_excluded_audit_matches_archived_fields(self):
        for week in WEEKS:
            path = ROOT/"output"/"validated_development_v1"/week/"excluded.csv"
            with path.open(encoding="utf-8-sig",newline="") as stream:
                archive = {r["unique_key"]:r for r in csv.DictReader(stream)}
            rows = self.get(f"/api/v1/cohorts/{week}/exclusions?limit=1000").json()["items"]
            self.assertEqual({r["unique_key"] for r in rows},set(archive))
            for row in rows:
                original = archive[row["unique_key"]]
                for axis in ("latitude","longitude"):
                    self.assertEqual(row[axis+"_token"],original[axis])
                    self.assertEqual(row[axis+"_status"],original[axis+"_status"])
                for field in ("coordinate_finding","exclusion_reason","hazard_review_reason","hazard_review_level"):
                    self.assertEqual(row[field],original[field] or None)
                for field in ("coordinates","priority_score","priority_tier"):
                    self.assertIsNone(row[field])

    def test_snapshot_and_evaluation_pins(self):
        p = self.get("/api/v1/cohorts/combined/provenance").json()
        self.assertEqual(p["evaluation_sha256"],MANIFEST)
        self.assertEqual({k:v["summary_sha256"] for k,v in p["runs"].items()},WEEKS)
        source = ROOT/"output"
        for relative in ("phase1_review/november/manifest.json","phase1_review/november/metrics.json",
                         "validated_development_v1/week2/scored_queue.csv","validated_development_v1/week1/summary.json",
                         "census_cache/tl_2024_36_tract.zip"):
            def corrupt(path,pin):
                return verified(path,"0"*64 if path==source/relative else pin)
            with self.subTest(file=relative),patch("demo_api.catalog.verified",corrupt),self.assertRaises(ValueError):
                Catalog(source)
