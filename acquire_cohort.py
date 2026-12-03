"""Capture a closed, evidence-approved 311/ERA5 reservation into an immutable local snapshot."""
import argparse
import hashlib
import json
import re
from contextlib import contextmanager
from datetime import UTC, datetime, time, timedelta
from email.utils import format_datetime, parsedate_to_datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

import weather_data as weather
from accessibility_data import digest
from clean_data import clean_311
from cohort_validation import NY, RESERVED, ROOT, check_window, checkpoint, incident_ids
from ingest_311 import FIELDS, TYPES, URL
from validate_cohort import check_dates, load_cohort, verified_bytes


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def timestamp(value):
    instant = datetime.fromisoformat(value)
    if instant.tzinfo is None:
        raise ValueError("Expected an offset-aware timestamp")
    return instant.astimezone(UTC)


def preflight(path, pin, start, end, now, archive):
    """Trust a pinned reviewer's interpretation of two independently archived evidence files."""
    record_bytes = verified_bytes(path, pin)
    record = json.loads(record_bytes)
    first = datetime.combine(start, time.min, NY).astimezone(UTC)
    last = datetime.combine(end, time.min, NY).astimezone(UTC)
    if (record["start"], record["end_exclusive"], record["timezone"]) != (str(start), str(end), NY.key):
        raise ValueError("Attestation covers a different reservation")
    reviewed = timestamp(record["confirmed_utc"])
    if not record["reviewer"].strip() or not last <= reviewed <= now:
        raise ValueError("Missing or premature reviewer confirmation")
    if set(record["providers"]) != {"nyc311", "era5"}:
        raise ValueError("Both providers require coverage evidence")
    evidence_hashes = {}
    for provider, dataset in (("nyc311", URL), ("era5", weather.URL)):
        item = record["providers"][provider]
        required_start = first if provider == "nyc311" else first - timedelta(hours=24)
        coverage_end = timestamp(item["coverage_end_exclusive_utc"])
        observed = timestamp(item["observed_utc"])
        if (item["endpoint"] != dataset or item["basis"] != "observed_coverage"
                or not item["source_reference"].strip() or not item["coverage_finding"].strip()
                or timestamp(item["coverage_start_utc"]) > required_start
                or not last <= coverage_end <= observed <= reviewed):
            raise ValueError(f"Insufficient observed coverage for {provider}")
        if provider == "era5" and (item["model"] != weather.MODEL
                or set(item["variables"]) != set(weather.VARIABLES)
                or set(item["boroughs"]) != set(weather.POINTS)):
            raise ValueError("ERA5 evidence must cover all frozen points and variables")
        source = (path.parent / item["evidence_file"]).resolve()
        source.relative_to(path.parent.resolve())
        content = verified_bytes(source, item["evidence_sha256"])
        if not content.strip() or source == path:
            raise ValueError("Expected a separate supporting evidence document")
        evidence_hashes[provider] = hashlib.sha256(content).hexdigest()
    # Reviewer documents can contain private correspondence or signed URLs.
    write_json(archive / "verification.json", {"attestation_sha256":pin, "provider_sha256":evidence_hashes})
    return reviewed


def public_response_metadata(headers):
    metadata = {}
    for key in ("Date", "Last-Modified"):
        if key in headers:
            try:
                instant = parsedate_to_datetime(headers[key])
                if instant.tzinfo is not None:
                    metadata[key] = format_datetime(instant.astimezone(UTC), usegmt=True)
            except (ValueError, OverflowError, TypeError):
                pass
    if "ETag" in headers:
        metadata["etag_sha256"] = hashlib.sha256(headers["ETag"].encode()).hexdigest()
    return metadata


def reject_auth_material(value):
    """Fail before archiving a public response that contains explicit authentication material."""
    if isinstance(value, list):
        for item in value:
            reject_auth_material(item)
    elif isinstance(value, dict):
        for key, item in value.items():
            if key.casefold().replace("_", "-") in {
                "authorization", "proxy-authorization", "cookie", "set-cookie", "x-app-token", "app-token",
                "x-api-key", "api-key", "apikey", "access-token", "refresh-token", "client-secret", "password"
            }:
                raise ValueError("Provider response contains credential metadata")
            reject_auth_material(item)
    elif isinstance(value, str) and re.search(
            r"(?i)\b(?:authorization|x-app-token|x-api-key|set-cookie)\s*:|\b(?:bearer|basic)\s+[A-Za-z0-9+/_.=-]{8,}", value):
        raise ValueError("Provider response contains credential metadata")


class Recorder:
    def __init__(self, root, transport, clock):
        self.root = root
        self.transport = transport
        self.clock = clock
        self.requests = []

    def get(self, url, params, filename):
        body, headers = self.transport(url, params)
        payload = json.loads(body)
        reject_auth_material(payload)
        path = self.root / filename
        path.parent.mkdir(exist_ok=True)
        with path.open("xb") as stream:
            stream.write(body)
        self.requests.append(dict(endpoint=url, parameters=params, file=filename,
                                  sha256=hashlib.sha256(body).hexdigest(), response_headers=public_response_metadata(headers),
                                  retrieved_utc=self.clock().astimezone(UTC).isoformat()))
        return payload


def pages(recorder, where, start, end, fields, label, page_size, expected):
    rows, seen = [], set()
    cursor = None
    clause = where
    while True:
        params = {"$select": ",".join(fields), "$where":clause,
                  "$order":"created_date ASC, unique_key::text ASC", "$limit":page_size}
        batch = recorder.get(URL, params, f"pages/{label}-{len(recorder.requests):05}.json")
        if not isinstance(batch, list) or len(batch) > page_size:
            raise ValueError("Invalid 311 page")
        if not batch:
            return rows
        for row in batch:
            key, stamp = row["unique_key"], row["created_date"]
            if not isinstance(key, str) or not key.strip() or key != key.strip() or key in seen:
                raise ValueError("Duplicate or invalid 311 ID")
            instant = datetime.fromisoformat(stamp)
            if instant.tzinfo is not None or not start <= instant.date() < end:
                raise ValueError("Out-of-window 311 creation time")
            position = (instant, key)
            if cursor is not None and position <= cursor:
                raise ValueError("311 cursor did not advance")
            if set(row) - set(fields) or ("complaint_type" in fields and row["complaint_type"] not in TYPES):
                raise ValueError("311 response violates query projection or complaint filter")
            cursor = position
            seen.add(key)
            rows.append(row)
        if len(rows) > expected:
            raise ValueError("Captured rows exceed bounded count")
        # Serialize a parsed timestamp and a quoted text literal for the last key.
        stamp = cursor[0].isoformat()
        key = cursor[1].replace("'", "''")
        clause = f"{where} AND (created_date > '{stamp}' OR (created_date = '{stamp}' AND unique_key::text > '{key}'))"


def capture_311(recorder, start, end, page_size, max_rows):
    types = ",".join("'" + name + "'" for name in TYPES)
    where = (f"created_date >= '{start}T00:00:00' AND created_date < '{end}T00:00:00' "
             f"AND complaint_type IN ({types})")
    def count(label):
        reply = recorder.get(URL, {"$select":"count(*) as n", "$where":where}, f"pages/count-{label}.json")
        if not isinstance(reply, list) or len(reply) != 1 or not re.fullmatch(r"[0-9]+", str(reply[0]["n"])):
            raise ValueError("Invalid bounded count")
        return int(reply[0]["n"])

    expected = count("before")
    if expected > max_rows:
        raise ValueError("Bounded count exceeds capture limit")
    rows = pages(recorder, where, start, end, FIELDS, "rows", page_size, expected)
    inventory = pages(recorder, where, start, end, ("created_date","unique_key"), "ids", page_size, expected)
    if (expected != len(rows) or count("after") != expected or
            [(r["created_date"], r["unique_key"]) for r in rows] !=
            [(r["created_date"], r["unique_key"]) for r in inventory]):
        raise ValueError("Bounded count or independent ID/time inventory changed")
    frame = pd.DataFrame(rows, columns=FIELDS, dtype="string")
    incident_ids(frame)
    check_dates(frame, start, end)
    frame.to_csv(recorder.root / "raw.csv", index=False)
    return frame


def capture_weather(recorder, eligible):
    inventory = []
    for borough, group in eligible.groupby("borough", sort=True):
        hours = weather.incident_hour(group.created_date)
        if hours.isna().any():
            raise ValueError("Invalid local incident hour")
        lat, lon = weather.POINTS[borough]
        params = dict(latitude=lat, longitude=lon, start_date=str((hours.min()-pd.Timedelta(hours=24)).date()),
                      end_date=str(hours.max().date()), hourly=",".join(weather.VARIABLES), timezone="GMT",
                      models=weather.MODEL, temperature_unit="celsius", precipitation_unit="mm")
        name = hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest() + ".json"
        hourly = weather.hourly_frame(recorder.get(weather.URL, params, "weather_cache/"+name))
        if weather.rolling_weather(hourly).reindex(hours).isna().any().any():
            raise ValueError("Incomplete ERA5 coverage of eligible incident hours")
        inventory.append(name)
    return inventory


@contextmanager
def capture_attempt(output):
    """Keep interrupted or inconsistent captures away from the publish destination."""
    with TemporaryDirectory(dir=output.parent) as temp:
        root = Path(temp) / "snapshot"
        root.mkdir()
        try:
            yield root
        except Exception as exc:
            if (root/"pages").exists():
                (root/"receipt.json").unlink(missing_ok=True)
                write_json(root/"failure.json", {"state":"failed_capture", "error_type":type(exc).__name__})
                root.rename(output.parent / (".failed-" + Path(temp).name))
            raise


def capture(output, evidence, pin, *, transport=None, clock=None, page_size=1000, max_rows=100000):
    """Only the registered reservation is acquirable. The CLI fixes the clock and transport."""
    start, end = RESERVED
    if transport is None:
        if clock is not None:
            raise ValueError("Clock injection requires a fixture transport")
        clock = lambda: datetime.now(UTC)
    elif clock is None:
        raise ValueError("Fixture transport requires an explicit clock")
    now = clock()
    check_window(start, end, "validation", now)
    output, evidence = output.resolve(), evidence.resolve()
    for path in (output, evidence):
        path.relative_to(ROOT / "output")
    if output.exists() or not 1 <= page_size <= 5000 or max_rows < 1:
        raise ValueError("Expected a fresh destination and valid capture limits")
    checkpoint()
    output.parent.mkdir(parents=True, exist_ok=True)
    with capture_attempt(output) as root:
        archive = root / "evidence"
        archive.mkdir(parents=True)
        try:
            confirmed = preflight(evidence, pin, start, end, now, archive)
        except (OSError, KeyError, TypeError, ValueError):
            raise ValueError("Cohort closed, provider availability unconfirmed. Check the pinned reviewer record.") from None
        if transport is None:
            # Only construct the network path after the real-clock and evidence gates.
            def transport(url, params):
                with requests.Session() as session:
                    session.trust_env = False
                    retries = Retry(total=3, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504],
                                    allowed_methods=["GET"])
                    session.mount("https://", HTTPAdapter(max_retries=retries))
                    try:
                        response = session.get(url, params=params, timeout=(10, 60), allow_redirects=False)
                    except requests.RequestException:
                        raise ConnectionError("Anonymous provider request failed") from None
                    if response.status_code != 200:
                        raise ValueError(f"Capture failed with HTTP {response.status_code}")
                    return response.content, response.headers
        recorder = Recorder(root, transport, clock)
        try:
            raw = capture_311(recorder, start, end, page_size, max_rows)
            retrieved = recorder.requests[-1]["retrieved_utc"]
            eligible = clean_311(raw)
            weather_files = capture_weather(recorder, eligible)
        finally:
            write_json(root/"requests.json", recorder.requests)
        completed = clock().astimezone(UTC).isoformat()
        times = [confirmed, *(timestamp(r["retrieved_utc"]) for r in recorder.requests), timestamp(completed)]
        if times != sorted(times):
            raise ValueError("Capture timestamps disagree with provider confirmation or request order")
        source = dict(source=URL, start=str(start), end_exclusive=str(end), records=len(raw),
                      sha256=digest(root/"raw.csv"), retrieved_utc=retrieved,
                      readiness=dict(available_utc=completed, era5_files=weather_files, eligible_records=len(eligible)),
                      cohort_closed_utc=datetime.combine(end, time.min, NY).astimezone(UTC).isoformat(),
                      provider_availability_confirmed_utc=confirmed.isoformat(), capture_complete_utc=completed,
                      attestation_sha256=pin)
        write_json(root/"source.json", source)
        for request in recorder.requests:
            verified_bytes(root/request["file"], request["sha256"])
        hashes = {p.relative_to(root).as_posix():digest(p) for p in sorted(root.rglob("*")) if p.is_file()}
        manifest = root/"manifest.json"
        write_json(manifest, {"files":hashes})
        manifest_hash = digest(manifest)
        load_cohort(root/"source.json", manifest, manifest_hash, start, end, "validation", clock())
        for name, expected in hashes.items():
            verified_bytes(root/name, expected)
        # Publication receipt is outside the hashed inputs to avoid a circular digest.
        write_json(root/"receipt.json", dict(state="validated_snapshot", asset_manifest_sha256=manifest_hash,
                                           validated_utc=clock().astimezone(UTC).isoformat()))
        root.rename(output)
    return manifest_hash


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--attestation", type=Path, required=True)
    parser.add_argument("--attestation-sha256", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print("Published asset manifest SHA-256:", capture(args.output, args.attestation, args.attestation_sha256))
