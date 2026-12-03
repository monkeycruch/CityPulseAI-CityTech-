"""Public synthetic demo startup, data boundaries and request handling."""

import unittest
from unittest.mock import patch

import httpx

from demo_api.public import create_app, main
from demo_api.sample import SAMPLE_SHA256, SampleCatalog


HOST = "citypulse-preview.onrender.com"


class PublicDemoTests(unittest.IsolatedAsyncioTestCase):
    def make_app(self):
        with patch.dict("os.environ", {"RENDER_EXTERNAL_HOSTNAME": HOST}, clear=True):
            return create_app()

    @staticmethod
    def client(app):
        return httpx.AsyncClient(
            base_url=f"https://{HOST}", transport=httpx.ASGITransport(app=app), trust_env=False,
        )

    async def test_verified_sample_is_the_only_data_source(self):
        app = self.make_app()
        with patch("demo_api.catalog.Catalog.__init__", side_effect=AssertionError("Archive access")):
            async with app.router.lifespan_context(app), self.client(app) as client:
                self.assertIsInstance(app.state.catalog, SampleCatalog)
                health = await client.get("/healthz")
                self.assertEqual(health.json(), {"status": "ok"})
                self.assertEqual(health.headers["X-CityPulse-Data-Kind"], "synthetic")
                cohorts = await client.get("/api/v1/cohorts")
                self.assertEqual(cohorts.json()["cohorts"], ["sample"])
                provenance = await client.get("/api/v1/cohorts/sample/provenance")
                self.assertEqual(provenance.json()["sample_sha256"], SAMPLE_SHA256)
                dashboard = await client.get("/")
                self.assertEqual(dashboard.status_code, 200)
                self.assertIn("connect-src 'self'", dashboard.headers["Content-Security-Policy"])

    async def test_archive_cohorts_and_files_are_unavailable(self):
        app = self.make_app()
        async with app.router.lifespan_context(app), self.client(app) as client:
            for cohort in ("week1", "week2", "combined"):
                for resource in ("incidents", "incidents/0001/score", "metrics", "provenance", "map"):
                    with self.subTest(cohort=cohort, resource=resource):
                        result = await client.get(f"/api/v1/cohorts/{cohort}/{resource}")
                        self.assertEqual(result.status_code, 404)
            for path in ("/output/phase1_review/november/manifest.json", "/docs", "/openapi.json"):
                self.assertEqual((await client.get(path)).status_code, 404)

    async def test_unexpected_hosts_are_rejected(self):
        app = self.make_app()
        async with app.router.lifespan_context(app), self.client(app) as client:
            for host in ("unexpected.example", f"{HOST}.unexpected.example", "127.0.0.1"):
                with self.subTest(host=host):
                    result = await client.get("/healthz", headers={"Host": host, "X-Forwarded-Host": HOST})
                    self.assertEqual(result.status_code, 400)
            self.assertEqual((await client.get("/healthz")).status_code, 200)

    async def test_corrupted_sample_stops_startup(self):
        app = self.make_app()
        with patch("demo_api.sample.Path.read_bytes", return_value=b"altered sample"):
            with self.assertRaisesRegex(ValueError, "fingerprint mismatch for sample.json"):
                async with app.router.lifespan_context(app):
                    self.fail("Public app started with a corrupt sample")

    async def test_request_limits(self):
        app = self.make_app()
        async with app.router.lifespan_context(app), self.client(app) as client:
            self.assertEqual((await client.get("/healthz?q=" + "x" * 2048)).status_code, 414)
            self.assertEqual((await client.get("/healthz", headers={"X-Large": "x" * 16384})).status_code, 431)
            request = client.build_request("GET", "/healthz", content=b"unexpected")
            self.assertEqual((await client.send(request)).status_code, 413)
            self.assertEqual((await client.post("/healthz")).status_code, 405)

    def test_configuration_requires_a_valid_host_and_port(self):
        for hostname in ("", "*", f"https://{HOST}", f"{HOST}:443"):
            with self.subTest(hostname=hostname), patch.dict(
                "os.environ", {"CITYPULSE_PUBLIC_HOST": hostname}, clear=True,
            ):
                with self.assertRaisesRegex(ValueError, "single hostname"):
                    create_app()
        with patch.dict("os.environ", {"CITYPULSE_PUBLIC_HOST": HOST, "PORT": "65536"}, clear=True):
            with self.assertRaisesRegex(ValueError, "PORT must be an integer"):
                main()

    def test_launch_honors_port_and_uses_one_worker(self):
        with patch.dict("os.environ", {"CITYPULSE_PUBLIC_HOST": HOST, "PORT": "5432"}, clear=True):
            with patch("demo_api.public.uvicorn.run") as run:
                main()
        run.assert_called_once()
        self.assertEqual(run.call_args.kwargs["port"], 5432)
        self.assertEqual(run.call_args.kwargs["workers"], 1)
        self.assertFalse(run.call_args.kwargs["proxy_headers"])
        self.assertEqual(run.call_args.kwargs["limit_concurrency"], 32)
