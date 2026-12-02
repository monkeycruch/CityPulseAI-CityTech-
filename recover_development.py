"""Recover the October calibration and both November development weeks into a named snapshot."""
import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from ingest_311 import URL, fetch_311
from run_pipeline import run

WINDOWS = {"october": ("2026-10-01", "2026-11-01"),
           "week1": ("2026-11-01", "2026-11-08"),
           "week2": ("2026-11-08", "2026-11-15")}


def recover(root):
    root.mkdir(parents=True, exist_ok=True)
    failures = []
    for label, (start, end) in WINDOWS.items():
        folder = root / label
        folder.mkdir(exist_ok=True)
        path = folder / "raw.csv"
        manifest = folder / "source.json"
        try:
            if path.exists() and manifest.exists():
                meta = json.loads(manifest.read_text())
                if (meta["start"], meta["end_exclusive"]) != (start, end) or hashlib.sha256(path.read_bytes()).hexdigest() != meta["sha256"]:
                    raise ValueError(f"Invalid cached snapshot: {label}")
                raw = pd.read_csv(path, dtype={"unique_key": "string"})
            else:
                raw = fetch_311(start, end, max_rows=100000)
                tmp = path.with_suffix(".partial")
                raw.to_csv(tmp, index=False)
                tmp.replace(path)
                meta = dict(source=URL, snapshot=root.name, start=start, end_exclusive=end,
                            retrieved_utc=datetime.now(timezone.utc).isoformat(),
                            records=len(raw), duplicate_key_rows=int(raw.unique_key.duplicated(keep=False).sum()),
                            sha256=hashlib.sha256(path.read_bytes()).hexdigest())
                manifest.write_text(json.dumps(meta, indent=2))
            print(label, meta, flush=True)
            calibration = None if label == "october" else root / "october/base/calibration.json"
            run(raw, folder / "base", calibration, {"start": start, "end_exclusive": end},
                normalization="citywide", severity_profile="v3")
            if label == "october":
                continue
            for script, args in [
                ("weather_data.py", ["--input", folder / "base/citypulse_real_311_scored.csv",
                                     "--cache", root / "weather_cache", "--output", folder / "weather"]),
                ("hazard_review.py", ["--input", folder / "weather/weather_scored.csv", "--output", folder / "review"]),
                ("facility_impact.py", ["--input", folder / "review/review_scored.csv", "--output", folder / "impact",
                                        "--baseline", "1.5", "--snapshot", root / "facility_cache/facdb.json"])]:
                subprocess.run([sys.executable, "-B", script, *args], check=True)
        except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
            failures.append(f"{label}: {error}")
    if failures:
        raise SystemExit("\n".join(failures))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot_dir", type=Path)
    recover(parser.parse_args().snapshot_dir)
