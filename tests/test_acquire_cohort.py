import hashlib
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import UTC, date, datetime
from io import StringIO
from pathlib import Path
from unittest.mock import Mock, patch

import pandas as pd

import acquire_cohort as ac
from validate_cohort import cached_weather


NOW = datetime(2026, 12, 22, tzinfo=UTC)


def evidence(root):
    providers = {}
    for name, url in (("nyc311", ac.URL), ("era5", ac.weather.URL)):
        support = root/(name+".txt")
        support.write_text("Synthetic reviewer evidence for a finite source publication interval.")
        providers[name] = dict(basis="observed_coverage", endpoint=url, source_reference="fixture bulletin",
                               coverage_finding="Fixture release inventory covers the NYC window.",
                               coverage_start_utc="2026-12-05T00:00:00Z",
                               coverage_end_exclusive_utc="2026-12-13T05:00:00Z",
                               observed_utc="2026-12-21T12:00:00Z", evidence_file=support.name,
                               evidence_sha256=ac.digest(support))
    providers["era5"].update(model="era5", variables=ac.weather.VARIABLES, boroughs=list(ac.weather.POINTS))
    data = dict(start="2026-12-06", end_exclusive="2026-12-13", timezone=ac.NY.key,
                reviewer="Fixture reviewer", confirmed_utc="2026-12-21T14:00:00Z", providers=providers)
    path = root/"review.json"
    ac.write_json(path,data)
    return path,data


class Transport:
    """Fixture provider honors a strict two-column continuation and records exact response bodies."""
    def __init__(self):
        self.requests = []
        self.rows = [dict(unique_key=k,created_date="2026-12-06T00:30:00",borough="QUEENS",
                          latitude="40.7", longitude="-73.8", complaint_type="Street Condition",
                          descriptor="Cave-in") for k in ("00001","00002")]
        self.rows[1].pop("latitude")
        self.defect = None

    def __call__(self,url,params):
        if url == ac.weather.URL:
            hours = pd.date_range(params["start_date"], params["end_date"]+" 23:00",freq="h")
            if self.defect == "short_weather":
                hours = hours[-2:]
            values = {v:[0.]*len(hours) for v in ac.weather.VARIABLES}
            response = dict(utc_offset_seconds=0, hourly_units=dict(temperature_2m="°C",precipitation="mm",snowfall="cm"),
                            hourly=dict(time=list(hours.strftime("%Y-%m-%dT%H:%M")),**values))
        else:
            assert url == ac.URL
            select = params["$select"]
            where = params["$where"]
            assert "created_date < '2026-12-13T00:00:00'" in where and "complaint_type IN" in where
            if select.startswith("count"):
                response = [{"n":str(len(self.rows)+(self.defect=="changed_count" and bool(self.requests)))}]
            else:
                assert params["$order"] == "created_date ASC, unique_key::text ASC"
                rows = self.rows
                if self.defect == "replaced_id" and select.startswith("created_date,"):
                    rows = [rows[0],rows[1] | {"unique_key":"00003"}]
                if "unique_key::text > '" in where and self.defect != "repeat_page":
                    after = where.split("unique_key::text > '")[-1].split("'")[0]
                    rows = [r for r in rows if r["unique_key"] > after]
                response = [{k:v for k,v in r.items() if k in select.split(",")} for r in rows[:params["$limit"]]]
        body = json.dumps(response,ensure_ascii=False,indent=1).encode()
        self.requests.append((url,params,body))
        return body,{"Date":"Tue, 22 Dec 2026 00:00:00 GMT"}


class AcquisitionTests(unittest.TestCase):
    def setUp(self):
        base = ac.ROOT/"output"
        base.mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=base)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path,self.record = evidence(self.root)
        self.transport = Transport()
        # Synthetic future fixture only. No live transport or scoring and no frozen assets replaced.
        self.freeze = patch.object(ac,"checkpoint")
        self.freeze.start()
        self.addCleanup(self.freeze.stop)

    def capture(self,now=NOW,**changes):
        return ac.capture(self.root/"result",self.path,ac.digest(self.path),clock=lambda:now,
                          transport=self.transport,page_size=1,**changes)

    def test_before_cutoff_and_closed_without_evidence_make_zero_requests(self):
        for when in (datetime(2026,12,13,4,59,59,tzinfo=UTC),datetime(2026,12,13,5,tzinfo=UTC)):
            with self.subTest(when=when),self.assertRaises(ValueError):
                self.capture(when)
            class FixedClock(datetime):
                @classmethod
                def now(cls,tz=None):
                    return when.astimezone(tz)
            with patch.object(ac,"datetime",FixedClock), patch.object(ac.requests,"Session") as session:
                with self.assertRaises(ValueError):
                    ac.capture(self.root/"result",self.path,ac.digest(self.path))
                session.assert_not_called()
        self.assertFalse(self.transport.requests)
        self.assertFalse((self.root/"result").exists())

    def test_provider_schedule_incomplete_coverage_and_tampering(self):
        for property_,value in (("basis","daily updates"),("coverage_end_exclusive_utc","2026-12-13T04:00:00Z"),
                                 ("model","best_match"),("evidence_sha256","0"*64),("variables",[])):
            entry=self.record["providers"]["era5"]
            original=entry[property_]
            entry[property_]=value
            ac.write_json(self.path,self.record)
            with self.subTest(field=property_),self.assertRaises(ValueError):
                self.capture()
            entry[property_]=original
        self.assertFalse(self.transport.requests)
        ac.write_json(self.path,self.record)
        class AfterApproval(datetime):
            @classmethod
            def now(cls,tz=None):
                return NOW.astimezone(tz)
        def intercept(session,url,**options):
            self.assertFalse(session.trust_env)
            self.assertIsNone(session.auth)
            self.assertNotIn("Authorization",session.headers)
            self.assertFalse(options["allow_redirects"])
            raise ac.requests.ConnectionError("synthetic-private-value")
        with patch.object(ac,"datetime",AfterApproval), patch.object(ac.requests.Session,"get",autospec=True,
                side_effect=intercept) as request:
            with self.assertRaisesRegex(ConnectionError,"^Anonymous provider request failed$"):
                ac.capture(self.root/"result",self.path,ac.digest(self.path))
            request.assert_called_once()

    def test_cursor_counts_two_exact_archives_and_validator_weather_key(self):
        marker = "synthetic-private-value"
        self.record["providers"]["era5"]["source_reference"] += "?signature=" + marker
        private_evidence = self.root/"era5.txt"
        private_evidence.write_text("Authorization: " + marker)
        self.record["providers"]["era5"]["evidence_sha256"] = ac.digest(private_evidence)
        ac.write_json(self.path,self.record)
        fixture = self.transport
        def response(url,params):
            body,headers = fixture(url,params)
            return body, headers | {"Authorization":marker, "Set-Cookie":marker, "ETag":marker}
        self.transport = response
        log = StringIO()
        with redirect_stdout(log),redirect_stderr(log):
            pin=self.capture()
        output=self.root/"result"
        manifest=json.loads(ac.verified_bytes(output/"manifest.json",pin))["files"]
        journal=json.loads((output/"requests.json").read_bytes())
        self.assertNotIn(marker,log.getvalue())
        for file in output.rglob("*"):
            if file.is_file():
                self.assertNotIn(marker.encode(),file.read_bytes())
        for row,(_,params,body) in zip(journal,fixture.requests,strict=True):
            self.assertEqual(set(row["response_headers"]),{"Date","etag_sha256"})
            self.assertEqual(ac.verified_bytes(output/row["file"],manifest[row["file"]]),body)
            self.assertEqual(row["parameters"],params)
            self.assertEqual(row["sha256"],hashlib.sha256(body).hexdigest())
        meta=json.loads((output/"source.json").read_bytes())
        self.assertEqual((meta["records"],meta["readiness"]["eligible_records"]),(2,1))
        self.assertEqual(len([r for r in journal if r["endpoint"]==ac.URL]),8)
        cached_weather(ac.weather.POINTS["Queens"],date(2026,12,5),date(2026,12,6),output,manifest,
                       set(meta["readiness"]["era5_files"]))
        self.assertEqual(json.loads((output/"receipt.json").read_bytes())["asset_manifest_sha256"],pin)
        with self.assertRaisesRegex(ValueError,"fresh"):
            self.capture()

    def test_failure_quarantines_evidence_and_never_publishes(self):
        for defect in ("repeat_page","replaced_id","changed_count","short_weather"):
            self.transport=Transport()
            self.transport.defect=defect
            with self.subTest(defect=defect),self.assertRaises(ValueError):
                self.capture()
            self.assertFalse((self.root/"result").exists())
        failures=list(self.root.glob(".failed-*"))
        self.assertEqual(len(failures),4)
        self.assertTrue(all((p/"failure.json").exists() and not (p/"receipt.json").exists() for p in failures))

    def test_row_cap_and_mislabeled_timestamp(self):
        with self.assertRaisesRegex(ValueError,"limit"):
            self.capture(max_rows=1)
        self.transport.rows[0]["created_date"]="2026-12-13T00:00:00"
        with self.assertRaisesRegex(ValueError,"Out-of-window"):
            self.capture()

    def test_all_excluded_has_no_weather_request(self):
        self.transport.rows[0].pop("latitude")
        self.capture()
        self.assertFalse(any(url==ac.weather.URL for url,_,_ in self.transport.requests))
        ready=json.loads((self.root/"result/source.json").read_bytes())["readiness"]
        self.assertEqual((ready["eligible_records"],ready["era5_files"]),(0,[]))

    def test_failed_transport_publishes_nothing(self):
        self.transport=Mock(side_effect=ConnectionError("retry budget exhausted"))
        with self.assertRaises(ConnectionError):
            self.capture()
        self.assertFalse((self.root/"result").exists())
        self.transport = lambda url,params: (json.dumps({"Authorization":"synthetic-private-value"}).encode(),{})
        with self.assertRaisesRegex(ValueError,"credential metadata"):
            self.capture()
        self.assertFalse(list(self.root.rglob("count-before.json")))

    def test_archived_november_weather_reproduces_all_ten_request_keys(self):
        archive = ac.ROOT/"output/recovery_v1"
        for week in ("week1","week2"):
            raw = pd.read_csv(archive/week/"raw.csv",dtype="string",keep_default_na=False)
            published = json.loads((ac.ROOT/"output/validated_development_v1"/week/"summary.json").read_bytes())
            def archived_get(url,params):
                self.assertEqual(url,ac.weather.URL)
                filename=hashlib.sha256(json.dumps(params,sort_keys=True).encode()).hexdigest()+".json"
                return (archive/"weather_cache"/filename).read_bytes(),{}
            destination=self.root/week
            destination.mkdir()
            recorder=ac.Recorder(destination,archived_get,lambda:NOW)
            keys=ac.capture_weather(recorder,ac.clean_311(raw))
            self.assertEqual(len(keys),5)
            self.assertEqual({r["sha256"] for r in recorder.requests},
                             {r["sha256"] for r in published["weather_inputs"].values()})
