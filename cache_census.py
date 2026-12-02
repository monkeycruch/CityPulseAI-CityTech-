"""Cache official 2024 tract inputs and table definitions without using the Census API."""
import hashlib
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import requests

CACHE = Path("output/census_cache")
BASE = "https://www2.census.gov/programs-surveys/acs/summary_file/2024/table-based-SF/"
FILES = [BASE + "documentation/ACS20245YR_Table_Shells.txt",
         "https://www2.census.gov/geo/tiger/TIGER2024/TRACT/tl_2024_36_tract.zip",
         *[BASE + f"data/5YRData/acsdt5y2024-{table}.dat" for table in ("b01001", "b18101")]]


def validate(path, name):
    if name.endswith(".zip"):
        with zipfile.ZipFile(path) as archive:
            if archive.testzip() or not all(f"tl_2024_36_tract.{ext}" in archive.namelist()
                                            for ext in ("shp", "shx", "dbf", "prj")):
                raise ValueError(f"Incomplete tract archive: {name}")
    else:
        with path.open("rb") as stream:
            header = stream.readline(4096).upper()
            if name.endswith(".dat"):
                if b"GEO_ID" not in header or name[-10:-4].upper().encode() not in header:
                    raise ValueError(f"Unexpected table header: {name}")
            elif b"TABLE" not in header:
                raise ValueError(f"Unexpected table definitions: {name}")


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    manifest = CACHE / "manifest.json"
    meta = json.loads(manifest.read_text()) if manifest.exists() else {}
    for url in FILES:
        name = url.rsplit("/", 1)[1]
        path = CACHE / name
        if path.exists():
            validate(path, name)
            date = meta.get(name, {}).get("retrieved_utc")
        else:
            temp = path.with_suffix(path.suffix + ".partial")
            with requests.get(url, stream=True, timeout=(20, 120)) as response:
                response.raise_for_status()
                with temp.open("wb") as out:
                    for chunk in response.iter_content(1024 * 1024):
                        out.write(chunk)
                length = response.headers.get("Content-Length")
                if length and not response.headers.get("Content-Encoding") and temp.stat().st_size != int(length):
                    raise ValueError(f"Truncated download: {name}")
            validate(temp, name)
            temp.replace(path)
            date = datetime.now(timezone.utc).isoformat()
        with path.open("rb") as src:
            checksum = hashlib.file_digest(src, "sha256").hexdigest()
        if name in meta and checksum != meta[name]["sha256"]:
            raise ValueError(f"Checksum mismatch: {name}")
        meta[name] = dict(url=url, retrieved_utc=date, bytes=path.stat().st_size, sha256=checksum)
        tmp = manifest.with_suffix(".tmp")
        tmp.write_text(json.dumps(meta, indent=2))
        tmp.replace(manifest)
        print(name, path.stat().st_size, checksum, flush=True)


if __name__ == "__main__":
    main()
